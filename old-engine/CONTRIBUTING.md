# Contributing

## Commit messages

Write commit messages for a **stranger** — someone reading them on GitHub with
no access to the maintainer's machine, chat, or play sessions.

Detailed, focused commits with a real "why" are good practice — keep them. The
only rule is: make them readable by people who weren't in the room.

- **Describe the change and the problem it fixes so it's reproducible from the
  message alone.** Don't point at things a reader can't see — private play
  logs, chat history, "today's session," "the logged bug." If a bug turned up
  during play, describe the *bug*, not where it was found.
- **Never include personal information** — real people's names, or any private
  content from saves or logs. `user_data/` is gitignored and stays local; keep
  it out of messages too.
- The reasoning behind a change is welcome and encouraged. The *private
  context* behind that reasoning is not — explain the why in terms a
  contributor could follow.

Good:

> `'pet village' matched a creature by fuzzy name search instead of caring for
> the village; route bare place names to the place first.`

Avoid:

> `fix the logged pet-village bug from today's play session.`
