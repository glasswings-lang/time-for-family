# Your word files

Everything in this document is a **plain text file you can edit**. No code, no
JSON, no syntax to learn beyond `one thing per line` or `your word = a thing the
game knows`. Lines starting with `#` are ignored. **Edits work on the very next
command — no restart.**

The game seeds each file the first time it needs it, then **your file wins**. If
you delete a word, it stops working. If you add one, it starts. That's the deal.

Your files live in **`user_data/text/park_words/`** and
**`user_data/text/species/<animal>/`**.

---

## The word lists

| File | What it controls | Example line |
|---|---|---|
| `park_words/actions.txt` | Your words for things you DO. Point any word at an action the game knows. | `boops = pet` |
| `park_words/meters.txt` | **Your names for care meters.** Point any food/drink/supply word at a meter. | `kibble = food`<br>`nectar = water` |
| `park_words/rooms.txt` | Your nicknames for rooms. | `the cottage = Indoor 1` |
| `park_words/room_types.txt` | Your names for KINDS of room. | `hutch = indoor` |
| `park_words/groups.txt` | Your names for groups of creatures. | `the oldies = elders` |
| `park_words/everyone.txt` | Words that mean "every creature". | `the gang` |
| `park_words/everywhere.txt` | Words that mean "in every room". | `all over the shop` |
| `park_words/newcomers.txt` | "Someone new" words, so `adopt` asks which animal. | `a wee one` |
| `park_words/create.txt` | What `make a ___` makes. | `pond = room` |
| `park_words/answers.txt` | Your yes / no words. | `mhm = yes` |
| `park_words/spellings.txt` | Little keyboard slips to mend. | `fro = for` |
| `park_words/describing.txt` | **Your words for describing creatures** — age, sex, mood, bond. | `wee ones = baby`<br>`lads = male` |
| `park_words/grouping.txt` | Words that make a group (`= all`) or get skipped (`= ignore`). | `the whole lot = all` |
| `park_words/politeness.txt` | Padding peeled off the front of a command. | `be a dear and` |
| `park_words/session_words.txt` | Your skip / cancel / done words during a walkthrough. | `nowt = skip` |
| `park_words/questions.txt` | **Your own ways of asking** — a whole phrase becomes a command. | `what critters can i get = animals` |

## Per-animal files

In `user_data/text/species/<animal>/` — one folder per animal:

| File | What it controls |
|---|---|
| `names_female.txt` / `names_male.txt` | **That animal's names.** One per line. |
| `colors.txt` | Their colours. |
| `descriptions.txt` | How they're described. |
| `pet_responses.txt` | What they do when you pet them. |
| `disabilities.txt` | Traits they can be born with. |

**Name style:** each animal is set to either *whole names* (picks from your list
as-is) or *markov* (blends your names into new ones). Markov needs a **big** list
to work — with only ~18 names it keeps producing the same handful of blends. If
an animal's names feel repetitive, the fix is usually **more names**, not a
different setting.

---

## What's left in code, and why

Every player-facing word list is now in a file above. Two small things stay in
code, and here's the honest reason rather than a shrug:

- **Grammar glue for answers** — `i`, `meant`, `mean`, `the`, `a`, `an`, `did`,
  `you`. These are only used to read a reply like "i meant Indoor 2", and one of
  them (`you`) overlaps with a walkthrough phrase (`you pick`), so making them
  editable risks breaking parsing for no gain. Say the word and I'll move them
  anyway — but I don't think you want them.
- **The game's own built-in question shapes** (`what can I adopt`). These are
  flexible patterns rather than fixed phrases. Your own phrasings live in
  `questions.txt` above and are checked first, so you can add any wording you
  like without touching them.

If you hit a word you can't change, that's a bug in this list, not a fact about
the game. Say so and it moves.

---

## Two known traps (being fixed)

1. **Editing an animal in-game rewrites ALL of its text files.** Change one
   setting (say, name style) through the in-game editor and it rewrites that
   animal's names, colours, descriptions, pet responses and disabilities from
   whatever the running game had in memory — silently undoing hand-edits. Until
   this is fixed, **edit an animal's text files OR its in-game settings, not
   both in the same session.**
2. **A "did you mean…?" question can swallow your next command.** If the game
   asks a question and you type something unrelated, it may read it as your
   answer. Say the command again if it looks like it went somewhere odd.
