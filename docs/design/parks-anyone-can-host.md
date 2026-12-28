# Parks anyone can host

**The end-state, as the keeper described it on 2026-08-21.** Their words, my writing —
the decisions here are theirs, the prose and the ordering are not, and none of
it is started or scheduled.

> secure the shit out of it first, then anyone can just... host a park, and
> others can point their clients at it.

Concretely: the park runs on a small server somewhere rather than on a laptop;
the console exists as an `.exe` so joining does not require a Python install;
and the address is `https://`, because a thing on the open internet that asks
for a password over plain HTTP is not something to hand to other people.

The keeper was explicit that the game is **not in a state for this yet**, and that
other environmental work comes first. This file exists so the shape is written
down, not so it gets built.

## Where it stands (28 Dec 2026)

Done since this was written: a shared park and one played alone run on one clock
(`dev/one_clock_smoke.py`); two servers can't open the same park on one port; a
visitor who never finishes asking is let go; other programs wait their turn for
the save. The server loads with every Windows-only piece blocked, but it has not
been run on a real Linux machine.

Not started: everything under "The hard part is who anybody is", below. A
service on Linux is stopped with a signal the server doesn't listen for yet, so
the last few seconds of looking around wouldn't be written down.

## The easy part is the part that looks hard

**HTTPS should not be written in Python.** Put a reverse proxy (Caddy, nginx)
in front: it obtains and renews certificates by itself, and `tff_server.py`
goes on speaking plain HTTP on localhost behind it, unchanged. No TLS code to
maintain, no expiry to be surprised by, and the proxy is also the natural place
for rate limiting. That is a config file, not a feature.

The `.exe` is likewise a known job rather than a new one — hearthkin already
ships a PyInstaller onedir build (`Hearthkin.spec` + `build.bat`); this project
would need its own spec and a version stamp, following that pattern.

## The hard part is who anybody is

Measured 2026-08-21, so it is a fact rather than a worry:

`tff_server.run_command` hands the typed line straight to `P.command` with no
filtering. The `blocked_reason` guard that refuses dangerous moves lives in
hearthkin's park keeper, where it protects a **kin** — the server has no
equivalent. There is one shared password and no notion of who anybody is. (**Built 29 Dec 2026:** a password each, an owner, and what each person may do: `tff_people.py`, `help people`. Still to do before strangers: https, slowing down somebody who keeps guessing, and a way to start on Linux with an owner and no launcher.)

So today, **holding the password means being able to do anything, including
`reset`.** That is fine for one household and its kin on a home network. It is
the whole problem for "anyone can host, anyone can join."

What that implies, roughly in order:

- passwords per player rather than one shared secret;
- a park having an owner, distinct from its visitors;
- a list of what a visitor cannot do, with `reset` at the top of it;
- rate limiting (the proxy can do most of this);
- and a look at where passwords travel — they are currently passed on the
  command line, which puts them in the process list.

None of that is networking. It is design work in the world model, which is why
it is the long pole and not the TLS.

## Before any of it: the files got big

The keeper's own suspicion, and it checks out. Measured the same day:

    tff_play.py        13,927 lines
    tff_engine.py       7,063
    tff_announcements   2,958
    tff_play_core.py    2,918
    ------------------------------
    main modules       33,948
    dev/ (105 smokes)  23,159

**`tff_play.py` was split on 2026-08-04 because it had reached 12,422 lines. It
is now larger than it was then.** The split moved 149 names into
`tff_play_core.py` and the file grew back past its own trigger in seventeen
days.

This is not a tidiness complaint. On the day this was written, a single
name-matching fault turned out to exist in **three separate places**, three
copies of the same one-line test, and fixing two of them looked exactly like
fixing none. That is what a 14,000-line module does: it defeats the one thing
keeping this project honest, which is a person being able to see the whole of
a rule at once.

A public park makes that worse rather than better, because a bug in a park
strangers can reach is no longer a private disappointment.

## What this file is not

It is not a plan, a schedule, or a promise. The keeper said the game is not ready and
listed other work first. If you are reading this looking for the next thing to
build, `docs/design/the-next-big-pieces.md` is that file, and this one is the
horizon behind it.
