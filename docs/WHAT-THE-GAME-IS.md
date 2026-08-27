# What the game is

**Who this is for:** you, when you don't remember. Not a technical document.
No code in it. You should be able to open this and know what state the game is
in without launching the server to find out.

Everything here was read out of the code, not remembered. Where a number is
given, that number is the one the game actually uses today.

---

## In one paragraph

You look after a park of small creatures. You dig for materials, build rooms
out of them, and welcome animals into those rooms — always a pair. You visit
them, top up their food and water, and pet them. Left with company they like,
they bond; bonded pairs have babies; babies grow up, grow old, and eventually
either settle into the village or go off into the wild. Old ones potter about
making things you can use to build more. You do all of it by typing plain
sentences, and every word the park says back to you is a word you can change.

Nothing punishes you. There is no failure state, no score, and no way to lose
an animal by not logging in.

---

## What you actually do

The loop, in the order you'd meet it:

1. **Dig** in the park for materials — sticks, stones, leaves, acorns.
2. **Build** a room out of them. Each kind of room has a recipe.
3. **Adopt** a pair of animals into it. Adoption is *space-first*: if there is
   no room that suits them with two free slots, the park says so and points you
   at building one, rather than putting them somewhere unsuitable.
4. **Go to** a room and **look**. A bare `look` shows the room you're standing
   in; out in the park it shows everything.
5. **Care** for them — `pet` gives affection, `refill` tops up the room's
   supplies, `care` does both. **You reach what is where you are.** You can
   water the whole park from anywhere, but you cannot cuddle something two
   rooms away.
6. **Wait.** Time is real time. Things happen while you're gone.
7. **Breed**, or let the park do it for you with `autobreed`.
8. **Name** things, **expand** rooms, **give** gifts, teach the game new words.

There are 36 verbs in total. `help` lists them all.

---

## The pieces

### Creatures

Each one has a name, a species, a sex, a colour, a personality line, and an
age. They pass through **baby → grown → elder → retired**, all on real-world
time, at a speed each species sets for itself.

They can carry a **disability**. This is a representation feature and it is
never a penalty. A creature with a disability pairs, breeds, raises babies,
takes affection and ages exactly like any other. The single place it changes
anything: a disabled creature never wanders off into the wild — they stay in
the village instead, so they always have a home.

### Rooms

A room is a *kind* of place with a number of slots and its own set of care
meters. Five kinds ship: indoor, outdoor, aquatic, aviary, glade — and you can
invent more. A room can be built for particular animals, and a room that names
a species always wins over an unclaimed one when the park is choosing where
somebody goes.

### The three places that aren't rooms

- **The park** — outdoors, where you stand when you aren't in a room. Where
  you dig.
- **The village** — a permanent sanctuary. For those who can't return to the
  wild, or who'd simply rather stay. Meters are frozen there; nothing breeds;
  nobody is waiting for anything.
- **The den** — an overflow catch. When a litter is born with nowhere to put
  it, the babies wait here through childhood. When they grow up they head for
  the wild, unless you welcome them into a room first.

### Time

**All time is real time. There are no game-days.** Everything is measured in
real seconds, and the world keeps running while you're away — the server has a
heartbeat, and when you come back the game catches up on what you missed and
tells you about it.

### Needs and meters

Two separate systems, deliberately:

- **Room meters** — food, water, litter, shelter, whatever that kind of room
  has. They run down over about **6 hours** from full to empty, faster in a
  busier room. `refill` tops them up.
- **Creature needs** — what a *species* wants looking after, written per
  species in a file you can edit. Petting is one of these. A need marked
  `never` doesn't run down at all: it's something you teach rather than
  maintain.

### Bonds, friendships, family

- Left in a room with somebody they could pair with, a creature's **bonding
  clock** runs. **30 minutes** of that and both halves can pair.
- Separately, creatures who spend about **90 minutes** in company become
  **friends** — up to **3** each.
- **Pairs are for life.** Moving somebody doesn't break a pair; only death does.
- The park tracks **family** — parents, siblings, offspring — and refuses to
  breed relatives too close together. Who counts as "too close" is a table in a
  file, not a rule in the code.

### Having babies

A pair can breed if they're both grown, rested (**a day** between litters),
not too closely related, and the room's meters are at least **30%** full. Each
attempt has about a **60%** chance of a litter, and a litter is **1–4** babies.
Babies land in the room if there's space, and in the den if there isn't.

### Old age

Retired creatures may wander off to the wild — it's a chance each time the
world checks, not a countdown, and disabled ones never do. Elders left in a
room **make things**: one item every so often, drawn from that room type's own
build recipe. So your elders quietly supply the materials for your next room.

### Things

You dig up common materials, rarer ones, and occasional treasures. They're used
to build and expand rooms, and can be **given** to creatures as gifts.

---

## How the pieces push on each other

A few loops worth knowing, because they're where the game actually lives:

- **Rooms make animals possible; elders make rooms possible.** Old creatures
  produce the materials for the next room, so an established park feeds its own
  growth without you digging forever.
- **Company makes bonds; bonds make babies; babies need space.** Room size is
  the real throttle on the park. `expand` is how you open it up.
- **Care gates breeding, gently.** Meters have to be at 30% for a pair to
  breed. That's the only place neglect changes anything, and it stops rather
  than punishes.
- **The den is pressure release, not a nursery.** It exists so a litter with
  nowhere to go isn't lost. Anyone left there grows up and leaves.
- **The village absorbs.** Anyone who can't or won't go to the wild ends up
  somewhere permanent, rather than nowhere.

---

## What's yours, without anybody writing code

This is the part that makes the game yours rather than a thing you were given.
It isn't a promise about the future — it is what already works today.

### The proof, first

The game **ships** with 13 species and 5 kinds of room. Your park currently has
**21 species and 11 kinds of room**. The extra 8 species and 6 room types were
made from inside the game, by answering questions — a chinchilla, a gryphon, an
owl, a tribble, a grain bin, a threshold, a patch of sky. No code was written
for any of them. That is the design working, and it is worth remembering when
it feels like everything needs a coder.

### Every word the park says

`announcements.txt` — currently **1,964 lines** — holds every sentence the game
can say to you. Change a line and the park says your version instead. Nothing
is hidden in the code: there are guards whose whole job is to fail the build if
somebody hard-codes a sentence you can't reach.

When the game later changes a line you never touched, yours follows along. The
moment you edit one, it's yours permanently and the game stops touching it.

### Every word the park *understands*

`park_words/` — **49 files** — is the other direction: what you can type.

Add a word, and it works. Write `word = off` to turn one off. Translate the
game by switching the English word off and adding your own. There are files for
verbs, room kinds, numbers, group words, politeness, spellings, how-close-we-are
words, meter names, the words for leaving, the words for everywhere.

`phrasings.txt` is the widest of them: **a shape you can type is a line in a
file.** Adding a new way to say something is a line, not a code change.

### The rules, not just the words

Some things that look like code turn out to be files too:

- **What a species needs looking after** — three labelled lines per need, in
  that species' own folder. Including what to call it and what you say when you
  do it.
- **Who counts as family** — which relations are too close to breed, as a
  table.
- **Where a describing word starts** — the point at which "peckish" becomes
  "hungry" is a number in a file.
- **Which animals a room is for**, and what its meters are called.

### What is NOT yours, and shouldn't be

The *shapes*. That a room holds a number of creatures; that time is real; that
a pair is a pair. Those are the game. The rule of thumb the project runs on:
**words are yours, rules are code** — and when something turns out to be a word
wearing a rule's coat, it gets moved out into a file.

---

---

## What state it's actually in

Checked 2026-08-26 by replaying the real play log, not from memory.

### Your park, right now

Your live park (`server_park.json`) holds **one room — "the house" — and four
cats**, all elders now: Cinders, spots, Luna and Rusty. It was started on
2026-08-20.

**Your bigger parks are not lost.** Every `reset` writes a backup first, and
there are nine of them sitting in `user_data/`. The largest, from 2026-08-03,
has **27 rooms and 13,564 creatures**. A more recent one from 2026-08-19 has
12 rooms — the night sky, the snail jail, the gryphon roost, the sprite fest,
the brownie town, the fish tank, glimmer depths. They are all still on disk.

### What the log says, and what it means

The play log covers **2026-07-17 to 2026-08-20** — 7,804 turns. **260 of them
(3%) looked like friction**, across 211 distinct commands.

That 3% is the number that has made the park feel unsafe to open. Replaying
those commands against the current code, on a copy of a park from the same
week: **nearly all of them already work.** Including these, which failed then
and don't now:

| what got stuck | what happens now |
|---|---|
| `needs` — *the very last thing typed before the log stops* | works; tells you what wants doing |
| `ambient off` | works; turns ambient observations off |
| `next` / `all` | explain themselves instead of "I don't know that word" |
| `look meaters` | offers "meters", and `yes` fixes it |
| `pet village` | pets the village, instead of guessing at creature names |
| `pet all` | redirects you to a room instead of failing |
| `night sky` (bare, no "go") | steps you into the room |
| `expand snale jail by 118 using treasure` | offers "the snail jail"; `yes` runs it |
| `go tank` | asks whether you meant the fish tank or the snail jail |

**The honest headline: the game is in much better shape than its own log
suggests.** The log is a historical document. Most of what it records as
friction was fixed in the weeks after it was written, and nobody ever went back
and told you.

### The one real gap found — and fixed the same day

**`areas` was not a word the game knew.** The feature worked all along — `put
the night sky in the upstairs` does what it says, and `where can i go` answers
*"The park is in areas: the aviaries, the upstairs, and elsewhere in the
park."* But asking by the obvious noun got *"I don't know the word 'areas'."*
It had been typed twice and refused twice.

Now `areas`, `my areas`, `list areas`, `what areas do i have` and `what areas
are there` all work. It was five lines in a list, not a code change.

**And the answer to "could I have fixed that myself?" is yes** —
`park_words/phrasings.txt`, one line: `areas = north`. That works today. It
also shows the limit of the idea: you would have had to know the target is
`north`, because a compass word is what lists areas in a park with no compass.
The file is genuinely open to you; the thing to type in it isn't always
guessable. Worth remembering when deciding what else to move out into files.

### A warning about how this list was made

The first version of this section was **wrong**, and the keeper caught it:
*"Make sure the stuck ones aren't quietly refusing because the park's
different?"*

Exactly so. The current park has one room. Half those commands name rooms that
no longer exist, so of course they refuse — and that refusal reads exactly like
a parser fault. It had already produced one false finding (`go aquatic`
reported broken, when in truth there was simply no aquatic room to go to; in a
park that has one, it works and offers you the choice).

`docs/design/reading-an-old-play-log.md` warns about this in as many words. It
had been read that same hour. **Replay against a park from the same week as the
log, or don't believe the answer.**
