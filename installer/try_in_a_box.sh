#!/bin/sh
# Inside a fresh Linux of some kind: install the copy meant for it, the way a
# person would, and play it with Orca listening. .github/workflows/release.yml
# runs this on each kind.
set -e
. /etc/os-release; echo "== $PRETTY_NAME"
case "$ID" in
debian|ubuntu)
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -q >/dev/null
    apt-get install -yq ./dist/time-for-family.deb xvfb xauth xdotool orca \
        at-spi2-core dbus-x11 procps speech-dispatcher python3-speechd >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    GAME=/usr/games/time-for-family ;;
fedora)
    dnf install -yq ./dist/time-for-family.rpm xorg-x11-server-Xvfb xauth xdotool \
        orca at-spi2-core dbus-x11 dbus-daemon procps-ng speech-dispatcher python3-speechd >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    GAME=/usr/bin/time-for-family ;;
opensuse*)
    zypper -nq --no-gpg-checks install --allow-unsigned-rpm ./dist/time-for-family.rpm \
        xvfb-run xorg-x11-server-Xvfb xauth xdotool orca at-spi2-core \
        dbus-1-daemon dbus-1-tools procps speech-dispatcher python3-speechd >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    GAME=/usr/bin/time-for-family ;;
arch)
    tar xzf dist/time-for-family-linux.tar.gz -C /opt
    # First without what it needs: it has to say what to install, and be right.
    said=$(/opt/time-for-family/time-for-family || true)
    pacman -Sy --noconfirm >/dev/null
    need=$(echo "$said" | sed -n 's/.*Arch, Manjaro: *sudo pacman -S //p')
    test -n "$need"
    pacman -Su --noconfirm --needed $need xorg-server-xvfb xorg-xauth xdotool orca \
        at-spi2-core dbus procps-ng which speech-dispatcher >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    GAME=/opt/time-for-family/time-for-family ;;
esac
# As an ordinary person, because nobody plays as root.
useradd -m player
exec su player -s /bin/bash -c "GAME=$GAME bash installer/try_it_linux.sh"
