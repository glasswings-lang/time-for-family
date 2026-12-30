# What each file does

**Who this is for:** the keeper, and anyone else who can't read the code but needs
to know what's in it. Plain words. No jargon. What a file *does*, not how.

Written 2026-08-26, because of this:

> *"I feel like I should walk through each bit of this fuckin thing and have
> you summarize what it does."*

And then, straight after, the better question:

> *"Those sound like solid containers. But is there other stuff mixed into
> them?"*

That second question is why this document has two halves. **Part 1 is the
map** — what each file is *for*. **Part 2 is the honest bit** — what's
actually inside that doesn't match the name on the tin. A map that only shows
the good news is the thing this project keeps getting burned by.

**A warning about trusting any of this.** Within five minutes of starting to
write it, `tff_parse.py` turned out to open with *"ISOLATED / NOT YET WIRED
IN"* — describing itself as not yet part of the game, while being used in six
places, one of which is the rule that makes "the front yard" mean that one
room instead of every outdoor room. Somebody wired it in and never changed the
first line. **Check the file before believing a note about the file** — this
one included.

---

## Part 1 — the map

### The world itself

| file | what it does |
|---|---|
| `tff_engine.py` | The brain. What exists, who's alive, ageing, breeding, rooms, needs, saving and loading. Knows nothing about words or windows — it runs with no screen at all. |
| `tff_announcements.py` | Every line the game can say, gathered in one place, so any of them can be reworded without touching code. |

### Typing at it

| file | what it does |
|---|---|
| `tff_play.py` | The front door. You type a sentence; it works out what you meant and does it. Still the big one. |
| `tff_play_core.py` | Shared plumbing underneath the verbs: saying things, reading your word files, matching a name you typed to a real thing. |
| `tff_play_turn.py` | The park while you take one turn, and when to write it back to disk. |
| `tff_play_where.py` | Where you're standing, and what the game last asked you. |
| `tff_play_who.py` | Working out who — or what — you meant, and asking you when it can't. |
| `tff_play_describe.py` | One sentence about one creature: name, mood, how grown, how fussed over. |
| `tff_play_care.py` | Looking after them — petting, refilling, and how it feels to be tended. |
| `tff_play_breed.py` | New arrivals — pairing, litters, and letting the park do it for you. |
| `tff_play_name.py` | Names — giving one, checking it's free, tidying up the ones nobody chose. |
| `tff_play_catalogs.py` | Catalogs — the lists of what KINDS of thing exist: species, room types, meters. |
| `tff_play_settings.py` | Settings — the handful of numbers the park runs on, and changing one by name. |
| `tff_play_build.py` | Building rooms — making them, growing them, shrinking them, and what you spend. |
| `tff_play_looking.py` | Looking — every view of YOUR park: a room, the whole park, bonds, meters, the memorial. |
| `tff_play_going.py` | Going — moving yourself, moving them, and the areas that give the park a shape. |
| `tff_play_frontdoor.py` | The front door — spelling fixes, politeness, phrasings, and the gate that checks a rule's slots. |
| `tff_play_switches.py` | Switches — turning parts of the park on and off, in your own words. |
| `tff_play_news.py` | The news — what the park tells you happened while you were away. |
| `tff_play_sound.py` | Sound — which cue goes with a reply, and never a cheerful one over a refusal. |
| `tff_play_verbs.py` | The verbs with no siblings — adopt, dig, give, let-live, convert, check my rules. |
| `tff_play_teaching.py` | Teaching — the park learning your words, and telling you which ones it knows. |
| `tff_play_authoring.py` | The question-and-answer walkthroughs for making a critter or a room type. |

### Words and shapes

| file | what it does |
|---|---|
| `tff_vocab.py` | Which words mean which verb, and the starting contents of your `park_words/` files. |
| `tff_parse.py` | Reads a typed line into its shape: verb, then the things it acts on. Owns the rule that **your room's own name always beats a type word**. |
| `tff_grammar.py` | What each verb expects after it. |
| `tff_help.py` | The help: a short menu, and a page for each thing on it. |
| `tff_slots.py` | Fills in a verb's blanks from what you typed. |
| `tff_phrases.py` | `phrasings.txt` — new ways to say things, added as a line in a file rather than as code. |
| `tff_rules.py` | One reader for all your rule files, and it can tell you what it couldn't understand. |
| `tff_aliases.py` | Your private nicknames for rooms. Never shown to anybody else. |

### Making content

| file | what it does |
|---|---|
| `tff_stages.py` | The list of stages an animal's life goes through, and what comes after what. |
| `tff_species_author.py` | Safely writes a new animal to disk. |
| `tff_room_author.py` | Safely writes a new room type to disk. |

### Playing with other people

| file | what it does |
|---|---|
| `tff_people.py` | Who can come into a shared park, with a password each, and what each of them may do. The owner runs it by typing. |
| `tff_update.py` | finding out there is a newer version of the game, asking, and getting it |
| `tff_lines_program.py` | the sentences about the game itself: reporting a problem, and updating |
| `tff_report.py` | saying something is wrong: the questions, and on the server, opening the GitHub issue |
| `tff_server.py` | One program owns the park, so two people can't overwrite each other. Also runs the heartbeat that keeps the world alive between commands. |
| `tff_client.py` | Lets the console play a local park or a remote one without caring which. |
| `tff_feed.py` | The shared "what just happened" list. |
| `tff_lock.py` | Stops two programs writing the save at the same moment. |
| `tff_carer.py` | Suggests the most useful looking-after job right now. |
| `tff_playlog.py` | Records every command and every reply. (The feed records what *landed*; this records *everything*, including the misses.) |

### Ways in

| file | what it does |
|---|---|
| `play.pyw` | The launcher — solo, host, or join. |
| `tff_console.pyw` | The window you actually play in. |
| `tff_term.py` | The same game from a plain terminal. |
| `deploy/set-up.py` | Puts a park on a website that's already on the server, with one command, and takes it off. |
| `deploy/page.html` | What somebody sees who opens that address in a browser. |
| `installer/open_game.py` | What the Windows, Mac and Linux programs do: open the game packed beside them. |
| `installer/build_windows.py` | Makes the Windows copy and its installer. |
| `installer/build_mac.py` | Makes the Mac copy. Run it on a Mac. |
| `installer/build_linux.py` | Makes the .deb, for Debian and Ubuntu. |
| `installer/try_it_linux.sh` | Plays the installed Linux copy on a hidden screen, and checks what Orca says. |
| `installer/time-for-family.iss` | The installer's recipe. |
| `installer/try_it.py` | Installs that copy, plays it, hosts, joins and uninstalls, where nobody can see. |
| `tff_sound.py` | Chimes, and talking to NVDA. |

---

## Part 2 — what's mixed in that shouldn't be

Read by going through every function in each file and asking "is this what the
file says it is?" Judgement, not a script. Listed worst-first.

### `tff_engine.py` — the world, plus three other jobs

The engine is supposed to be "what exists and what happens to it". Three
separate things live in there that aren't that:

1. **Loading and updating content files.** Copying the factory content on
   first launch, migrating old layouts, and the whole top-up machinery that
   carries newly-shipped words into a park that already exists. That's a
   *filing* job, not a *world* job, and it's a big one.
2. **Turning numbers into words.** "3 hours 20 minutes", "newborn", reading
   "5 minutes" back out of what a modder typed. That's wording.
3. **Bits of English.** Making a word plural, joining names into a list with
   "and". Small, but they're language, and language is supposed to live where
   language lives.

Everything else in there really is the world: ageing, breeding, needs, meters,
rooms, bonds, family, digging, gifts, recipes, saving.

### `tff_play_core.py` — not a container, a spill tray

**This one is honest about itself and it's worth knowing.** When `tff_play`
first got too big, 149 things were moved out into `tff_play_core`. But nobody
asked *what kind of thing* any of them were — they were just the bits
everything else needed. Its own notes call it "the bottom of every bucket
tipped into one new bucket."

So the answer to "is other stuff mixed in" is: **it is nothing but mixed
stuff.** That's what it is. It's the leftovers drawer.

It's not useless — things genuinely shared by everything do belong at the
bottom. But it grew today (from things coming *down* out of the verbs), and at
some point it wants sorting the same way the verbs are being sorted.

### `tff_play.py` — everything not yet sorted

The remaining verbs, all still in one pile: looking, going places, breeding,
building, naming, settings, catalogues, the news, and the front door that ties
them together. This is the file the whole bucket-sorting exercise is working
through. It was 12,593 lines on the morning of 2026-08-26 and is under 9,000
now. Seven groups have come out. What is left: looking, going places,
building rooms, the catalogues (the lists of what KINDS of things exist), the
news, teaching words, settings, and the front door that ties them together.

### `tff_aliases.py` — nicknames, plus a command

Mostly clean. One function handles the `remember X as Y` command itself —
reads what you typed, works out which room you meant, saves it. That's a verb,
living in the storage layer rather than with the other verbs. *(Checked by
opening it, not guessed from its name.)*

### `tff_playlog.py` — the log, plus a verdict

Records everything, which is its job. It also decides whether a reply **looks
stuck** — an opinion about a reply, not a recording of it. Arguably fine,
since that flag is what makes the log useful for bug-hunting. Noted rather
than condemned.

---

## Three things this document accused and then had to take back

Kept in, deliberately, because they are more instructive than the findings.

The first draft of Part 2 also flagged `tff_grammar`, `tff_vocab` and
`tff_client`. All three were written from reading **function names**. Opening
the actual files killed all three:

- **`tff_grammar` "has the help screen mixed in".** Wrong, then. (Since 22 Dec
  2026 the help is written pages, in `tff_help`, with a check that types every
  line and finds any command left out.) The help text was
  *generated from* the verb table, on purpose, because hand-written help
  drifts — the old hand-maintained block was still advertising a command that
  had been retired hours earlier, and listed fifteen verbs when the game had
  twenty-eight. That isn't display leaking into a lookup table; it's the table
  describing itself so it can't lie. Good design, accused of being a mess.
- **`tff_vocab` "has resolving mixed in".** Wrong, and the distinction matters:
  those functions match a phrase against **word tables**. `tff_play_who`
  matches a phrase against **the world** — actual creatures, actual rooms.
  Different jobs that sound identical from the outside.
- **`tff_client` "makes a judgement about English inside the network layer".**
  Wrong, and it's the opposite of the truth. That function is four lines that
  hand the question straight to the text layer — and it exists *because* it
  used to be a local copy that had drifted out of step. Somebody already fixed
  exactly the bug this document was accusing it of.

**Three of the first four things checked were wrong.** Which is the whole
lesson: a function's name tells you what somebody hoped it was. Only opening
it tells you what it is. Everything left in Part 2 above was checked by
reading; if something here is ever disputed, open the file — the file wins.

### The ones that are genuinely what they say

`tff_slots`, `tff_phrases`, `tff_rules`, `tff_feed`, `tff_lock`, `tff_carer`,
`tff_species_author`, `tff_room_author`, `tff_announcements`, `tff_play_turn`,
`tff_play_where`, `tff_play_who`, `tff_sound`, `tff_grammar`, `tff_vocab`,
`tff_client`, `tff_parse`, `tff_play_describe`, `tff_play_care`,
`tff_play_breed`, `tff_play_name`, `tff_play_catalogs`, `tff_play_settings`,
`tff_play_build`, `tff_play_looking`, `tff_play_going`, `tff_play_news`, `tff_play_switches`, `tff_play_frontdoor`,
`tff_play_sound`, `tff_play_verbs`, `tff_play_teaching`.

Twenty-one of thirty-one — four of them added after the accusations above
were checked and withdrawn. The genuinely mixed ones are `tff_engine`,
`tff_play`, `tff_play_core`, and two small strays in `tff_aliases` and
`tff_playlog`.

---

## What this means, practically

Nothing here is broken. A thing living in the wrong file still works.

What it costs is **being able to find things** — and that has a real, measured
consequence in this project. The keeper's own diagnosis of it, 2026-08-26:

> *"The buckets got huge. So of course you have to grep through. And when you
> grep through, you lose context, and so you build stuff that's already there.
> It's just become a compounding cycle."*

That is exactly what happened. A single name-matching fault once existed in
three separate copies of the same one-line test, and fixing two of them looked
identical to fixing all three. Nobody wrote it three times on purpose — the
file was too deep to see that it was already there.

So the sorting isn't tidiness. It's the thing that lets a file be **read**
instead of **searched**.
