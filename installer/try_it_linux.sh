#!/bin/bash
# Play the installed Linux copy, start to finish, with Orca listening:
#
#     bash installer/try_it_linux.sh
#
# Install dist/time-for-family.deb first. Also needs xvfb, xdotool, orca and
# dbus-x11. It all happens on a screen nobody is looking at, in a throwaway home,
# and what's checked is what ORCA says, not what's drawn.
set -u
export HOME=$(mktemp -d) GTK_THEME=Adwaita
cat > "$HOME/play.sh" <<'IN'
/usr/libexec/at-spi-bus-launcher --launch-immediately 2>/dev/null &
orca --replace --debug --debug-file="$HOME/orca.txt" >/dev/null 2>&1 &
sleep 4
win() { for i in $(seq 60); do W=$(xdotool search --onlyvisible --name "$1" 2>/dev/null | tail -1); [ -n "$W" ] && return 0; sleep .25; done; echo "never saw: $1"; return 1; }
heard() { for i in $(seq 60); do grep -q "SPEECH OUTPUT.*$1" "$HOME/orca.txt" && { echo "  PASS  Orca said: $1"; return; }; sleep .25; done; echo "  FAIL  Orca never said: $1"; }
say() { xdotool type --delay 15 "$1"; xdotool key Return; }
/usr/games/time-for-family 2>"$HOME/one.txt" & 
win "^Time for Family$"; xdotool windowfocus $W; sleep 1
for k in 1 2 3 4; do xdotool key Tab; sleep .4; done
xdotool key alt+p
win "Console"; xdotool windowfocus $W
heard "empty and waiting"
say "dig 300"; heard "Dug 300 times"
say "build indoor"; heard "Built Indoor 1"
say "adopt cat"; heard "a pair of cats"
xdotool key shift+Tab; sleep 1; xdotool key Tab; sleep 1
heard "Park file"; heard "Your name"; heard "Transcript"; heard "Command"
say "quit"; sleep 2
pgrep -f open_game.py >/dev/null && echo "  FAIL  it's still open" || echo "  PASS  it closed"
pkill orca
IN
timeout 100 dbus-run-session -- xvfb-run -a -s "-screen 0 1280x900x24" bash "$HOME/play.sh" 2>&1 | grep -v "dbus-daemon\|SpiReg\|X connection"
P="$HOME/.local/share/time-for-family/server_park.json"
grep -q '"cat"' "$P" && echo "  PASS  the cats are in the park" || echo "  FAIL  no park with cats in it at $P"
grep -v "pixbuf\|^$" "$HOME/one.txt"
[ -n "${SHOW:-}" ] && grep "SPEECH OUTPUT" "$HOME/orca.txt" | cut -c1-240
rm -rf "$HOME"
