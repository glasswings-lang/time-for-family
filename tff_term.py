"""tff_term.py -- play the park from a plain terminal, local or over a server.

    python tff_term.py                                  # solo, ./state.json
    python tff_term.py my_park.json                     # solo, a named save
    python tff_term.py --server http://localhost:8765 --password SECRET --name Ada

WHY THIS EXISTS
---------------
There was no way to play a SERVER from a terminal. tff_console.pyw can, but it
is a wxPython window -- it needs a desktop. tff_client.py has the whole network
side (ServerBackend: command, feed, ping) and no way to run it. So the only
remote play was "open the GUI", which rules out a plain shell, an SSH session,
a headless box, and anything driving the game from a script.

The keeper, on wanting to be played with: "I think you'd have to run *something*
with the server args. Actually, even if you can't connect, it'd be a good thing
to have written down somewhere -- how would one connect from a terminal."

It was worth writing down. It turned out to be worth writing.

WHAT IT DOES
------------
Read a line, send it, print the reply. Between turns it prints anything other
players (or a kin) have done, so a shared park still feels shared. Ctrl-C or
'quit' leaves; the park is saved by the server (or by each command, solo).

'quit'/'exit' are handled HERE and never sent -- they are not park commands, and
a park that took 'quit' as a creature name would be a poor joke.
"""

import sys
import time

import tff_feed


def _leaving_words():
    """The words that mean "I'm done for now", from park_words/leaving.txt.

    They were hard-coded here as ("quit", "exit", "bye") -- while that file's
    own header told the player, in as many words: "Works in the console AND at
    a plain terminal -- they read this same file, so a word you add works
    whichever way you opened the game." The console did. This did not. So a
    word added there simply failed at a terminal, with the file insisting it
    should work, which is the worst failure shape in this project: you make the
    change, nothing happens, and the reasonable conclusion is that the whole
    system is broken.

    Falls back to the shipped set if anything at all goes wrong -- being unable
    to read a file must never trap somebody in the game with no way out.
    """
    try:
        import tff_vocab
        import tff_play
        return set(tff_vocab.leaving_words(tff_play._vocab_dir()))
    except Exception:
        return {"quit", "exit", "bye"}

BANNER = "Type a command, or 'help'. Ctrl-C or 'quit' to leave."


def _parse(argv):
    """(save_path, server, password, name) from the command line."""
    save, server, password, name = None, None, "", ""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--server" and i + 1 < len(argv):
            server = argv[i + 1]
            i += 2
        elif a == "--password" and i + 1 < len(argv):
            password = argv[i + 1]
            i += 2
        elif a == "--name" and i + 1 < len(argv):
            name = argv[i + 1]
            i += 2
        elif a in ("-h", "--help"):
            print(__doc__.strip())
            raise SystemExit(0)
        elif not a.startswith("-"):
            save = a
            i += 1
        else:
            print("I don't know the option %r. Try --help." % a)
            raise SystemExit(2)
    return save, server, password, name


def _backend(save, server, password, name):
    import tff_client
    if server:
        if not name:
            name = input("What should the park call you? ").strip() or "guest"
        back = tff_client.ServerBackend(server, password, name)
        try:
            ok = back.ping()
        except Exception as exc:
            # A wrong password comes back as a 401, and answering that with
            # "is the server running?" sends you to check the wrong thing --
            # the server answered you, it just said no.
            if getattr(exc, "code", None) == 401:
                print("The park is there, but that password isn't right.")
            else:
                print("Couldn't reach %s -- %s: %s"
                      % (server, type(exc).__name__, exc))
                print("Is the server running, and is the address right?")
            raise SystemExit(1)
        if not ok:
            print("The server answered but wouldn't let me in -- check --password.")
            raise SystemExit(1)
        print("Connected to %s as %s." % (server, name))
        return back
    # LocalBackend wants a name too -- it is what per-player room nicknames and
    # the 'who is standing where' state are keyed on, so an empty one would put
    # every solo player in the same anonymous bucket.
    back = tff_client.LocalBackend(save or "state.json", name or "you")
    print("Playing %s on this machine, as %s." % (save or "state.json", name or "you"))
    return back


def _show_others(back, seen, me=""):
    """Print what anyone ELSE has done since we last looked.

    Skips your own moves. The feed carries them too, so without this the park
    echoes your dig straight back at you under your own name, one line after
    you've read the result -- which reads like it happened twice.
    """
    try:
        entries, count = back.read_new(seen)
    except Exception:
        return seen                       # a feed hiccup must never end the game
    for e in entries or []:
        who = (e.get("who") or "someone").strip()
        if me and who.lower() == me.strip().lower():
            continue
        text = tff_feed.as_news(who, e.get("text") or "").strip()
        if text:
            print("\n  [%s] %s" % (who, text))
    return count


def main(argv):
    save, server, password, name = _parse(argv)
    back = _backend(save, server, password, name)
    try:
        seen = back.feed_count()          # start from 'now', not the whole history
    except Exception:
        seen = 0

    print(BANNER)
    try:
        print("\n" + back.command("look"))
    except Exception as exc:
        print("Couldn't look around: %s" % exc)

    while True:
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye -- the park keeps going without you.")
            return 0
        if not line:
            continue
        if line.lower() in _leaving_words():
            print("Bye -- the park keeps going without you.")
            return 0
        try:
            print("\n" + back.command(line))
        except Exception as exc:
            # Never lose the session over one bad turn: a dropped connection or
            # a slow server should cost you the command, not the evening.
            print("\nThat didn't get through -- %s: %s" % (type(exc).__name__, exc))
            time.sleep(0.5)
            continue
        seen = _show_others(back, seen, getattr(back, 'name', ''))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
