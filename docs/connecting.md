# Connecting to a park

Three ways in. The first two open a window; the third stays in the terminal.

## The easy way — `play.pyw`

Double-click it, pick a mode, done. Solo, host-and-play, or join someone.
This is the one to use normally.

## From a terminal, with a window — `tff_console.pyw`

```
python tff_console.pyw my_park.json
python tff_console.pyw --server http://localhost:8765 --password SECRET --name Ada
```

Opens the console window. The `--server` / `--password` arguments have been
here since 2026-07-11.

## From a terminal, staying in the terminal — `tff_term.py`

```
python tff_term.py                                                    # solo, ./state.json
python tff_term.py my_park.json --name Ada                            # solo, a named save
python tff_term.py --server http://localhost:8765 --password SECRET --name Ada
```

No desktop needed, so this is the one for an SSH session, a headless box, or
anything driving the game from a script. Type a line, read the reply. `quit`,
`exit` or Ctrl-C leaves; what other people do shows up between your turns.

## Hosting

```
python tff_server.py my_park.json --password SECRET --host 0.0.0.0 --port 8765
```

`--host 0.0.0.0` is what makes it reachable from other machines; leave it off
and only this computer can connect. Then join it with either client above.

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

Rozaya, 2026-08-02: *"even if you can't connect, it'd be a good thing to have
written down somewhere -- how would one connect from a terminal."* Writing it
down turned up the gap.

`dev/term_smoke.py` starts a real server on a spare port and plays against it,
so this stays true.
