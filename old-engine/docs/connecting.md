# Connecting to a park

Three ways in. The first two open a window; the third stays in the terminal.

## The easy way — `play.pyw`

Double-click it, pick a mode, done. Solo, host-and-play, or join someone.
This is the one to use normally.

## From a terminal, with a window — `tff_console.pyw`

```
python tff_console.pyw my_park.json
python tff_console.pyw --server 127.0.0.1:8765 --password SECRET --name Ada
```

Opens the console window. The `--server` / `--password` arguments have been
here since 2026-07-11.

## From a terminal, staying in the terminal — `tff_term.py`

```
python tff_term.py                                                    # solo, ./state.json
python tff_term.py my_park.json --name Ada                            # solo, a named save
python tff_term.py --server 127.0.0.1:8765 --password SECRET --name Ada
```

No desktop needed, so this is the one for an SSH session, a headless box, or
anything driving the game from a script. Type a line, read the reply. `quit`,
`exit` or Ctrl-C leaves; what other people do shows up between your turns.

## What the address may look like

Since 2026-08-21 all of these mean the same thing:

```
127.0.0.1              127.0.0.1:8765         http://127.0.0.1:8765/
```

No `http://` needed, no port needed (8765 is assumed), a trailing slash and
stray spaces ignored, a whole URL pasted from somewhere still fine. `https://`
is left alone if you meant it. Before that, leaving the scheme off answered
`unknown url type: 127.0.0.1`, which reads like the park being down.

To reach a park on another machine, use that machine's address on the network
in place of `127.0.0.1`.

`localhost` works, and is no longer the slow one. It used to cost about two
seconds **per command** — a computer has two kinds of address, `localhost`
names both, Windows tries the newer one first, and the park only answered on
the older one. So every command waited for the first attempt to give up. The
park answers on both now.

## Hosting

```
python tff_server.py my_park.json --password SECRET --host 0.0.0.0 --port 8765
```

`--host 0.0.0.0` is what makes it reachable from other machines; leave it off
and only this computer can connect. Then join it with either client above.

## Which file is which park

A park file is just a file — copy it, rename it, keep as many as you like.

- `user_data/server_park.json` — what the server opens by default.
- `user_data/server_park_restored.json` — the big restored park: 27 rooms,
  about 13,500 creatures.
- `user_data/server_park.json.before-reset-*.bak` — copies taken automatically
  before a reset, named for the date. **These are ordinary park files.** Hand
  one straight to the console or the server and it opens.
- `state.json` in the project folder — the default solo park.

Two files travel beside each park: `<park>.play.jsonl` (every command typed and
what the park said back) and `<park>.feed.jsonl` (what everybody did, with
names).

**The first `look` at a park you have not opened in weeks is slow** — about
eight seconds on the big restored one. It is narrating everything that happened
while you were away. After that it is about half a second a turn. Nothing is
wrong.

---

## The bit that's confusing, and why

**The park file and `--server` are arguments to two different programs.**

- The **server** owns the save. It takes the park file.
- A **client** never touches the save — it asks the server. It takes
  `--server` and `--password`.

`play.pyw`'s host mode does both in one go, which is why they look like one
argument list:

```python
addr  = start_host(park, pw, port)                       # server: park file
frame = ConsoleFrame(None, server=addr, password=pw)     # client: address
```

So if you're hosting you need both, and if you're joining someone else's park
you must NOT pass a park file — you haven't got their park, and the one you
have is a different world.

## Why the terminal one exists

Everything it needed already existed: `tff_client.ServerBackend` has
`command`, `read_new` and `ping`. There was just no way to run it, so remote
play meant "open the GUI".

The keeper, 2026-08-02: *"even if you can't connect, it'd be a good thing to have
written down somewhere -- how would one connect from a terminal."* Writing it
down turned up the gap.

`dev/term_smoke.py` starts a real server on a spare port and plays against it,
so this stays true. `dev/server_address_smoke.py` pins the address forms and
`dev/dual_stack_smoke.py` pins that the park answers at both kinds of address.

## When it will not connect

- **"unknown url type"** — an old version; the address needed `http://` in
  front of it. It does not any more.
- **"bad or missing password"** — wrong password, or the server was started
  with a different one.
- **Nothing at all** — the server is not running, or it is on another port. The
  window you started it in prints the address it is on.
- **You wanted your own park and got a different one** — `--server` JOINS a
  running park and ignores any file named beside it. To open a file, leave
  `--server` off entirely.
