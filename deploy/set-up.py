"""Put this park on a website you already have, with one command:

    sudo python3 time-for-family/deploy/set-up.py example.com/park

and take it off again (the park itself stays, in user_data):

    sudo python3 time-for-family/deploy/set-up.py example.com/park --remove

The website has to be on this server already, run by nginx, with its certificate
(certbot). It needs no new name and no new certificate, and installs nothing.

What it does, all of it safe to do twice:
  1. writes user_data/server.txt, if there isn't one, asking whose park it is;
  2. adds a service, so the park runs now and whenever the server starts. It runs
     as whoever owns this folder, shut inside this folder, with no way to call out;
  3. puts a small page on the website, for anyone who opens the address in a
     browser;
  4. adds one line to the website's settings. The old ones are copied into
     user_data first, and put back at once if anything about the new is wrong;
  5. knocks on the real address, and says in plain words whether it worked.
"""

import getpass
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEEP = ROOT / "user_data"
SERVICE = Path("/etc/systemd/system/time-for-family.service")
SNIPPET = Path("/etc/nginx/snippets/time-for-family.conf")
LINE = "\tinclude %s;\n" % SNIPPET
# The game is shut off from the internet (below), so reports are delivered by a
# small helper of their own that runs every few minutes and does nothing else.
DELIVER = SERVICE.with_name("time-for-family-reports.service")
CLOCK = SERVICE.with_name("time-for-family-reports.timer")

DELIVER_UNIT = """\
# Made by {root}/deploy/set-up.py
[Unit]
Description=Time for Family, delivering players' reports
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User={user}
WorkingDirectory={root}
ExecStart=/usr/bin/python3 -c "import tff_report; tff_report.file_them()"
ProtectHome=tmpfs
BindPaths={root}
ProtectSystem=strict
ReadWritePaths={root}
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
"""

CLOCK_UNIT = """\
# Made by {root}/deploy/set-up.py
[Unit]
Description=Time for Family, delivering players' reports

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
"""

UNIT = """\
# Made by {root}/deploy/set-up.py
[Unit]
Description=Time for Family
After=network.target

[Service]
User={user}
WorkingDirectory={root}
ExecStart=/usr/bin/python3 tff_server.py user_data/server.txt
Restart=on-failure
RestartSec=5
TimeoutStopSec=30

# Shut inside its own folder: if somebody ever found a hole in the game, there's
# nothing else to reach, and nobody outside to call.
ProtectHome=tmpfs
BindPaths={root}
ProtectSystem=strict
ReadWritePaths={root}
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
IPAddressDeny=any
IPAddressAllow=localhost
MemoryMax=700M

[Install]
WantedBy=multi-user.target
"""

NGINX = """\
# Made by {root}/deploy/set-up.py
location = {path} {{
    return 301 {path}/;
}}
# In a browser: an ordinary page.
location = {path}/ {{
    try_files {path}/index.html =404;
}}
# Everything the game asks for.
location ^~ {path}/ {{
    proxy_pass http://127.0.0.1:{port}/;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_read_timeout 60s;
    client_max_body_size 64k;
    # Passwords ride in the address when the news is asked for: keep them out.
    access_log off;
}}
"""


def stop(why):
    print("\nSTOPPED: %s" % why)
    sys.exit(1)


def run(*cmd):
    done = subprocess.run(cmd, capture_output=True, text=True)
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def answer(url):
    """The number a web address answers with, or 0 for no answer."""
    try:
        with urllib.request.urlopen(url, timeout=15) as page:
            return page.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:
        return 0


def find_site(host):
    """(file, whole text, where the secure part's server_name line ends, its folder)."""
    for link in sorted(Path("/etc/nginx/sites-enabled").iterdir()):
        path = link.resolve()
        words = path.read_text()
        for start in re.finditer(r"(?m)^\s*server\s*\{", words):
            depth, end = 1, start.end()
            while depth and end < len(words):
                depth += {"{": 1, "}": -1}.get(words[end], 0)
                end += 1
            block = words[start.end():end]
            named = re.search(r"(?m)^[ \t]*server_name\s+([^;]*);[^\n]*\n", block)
            folder = re.search(r"(?m)^[ \t]*root\s+([^;]+);", block)
            if (named and host in named.group(1).split() and folder
                    and re.search(r"(?m)^[ \t]*listen\s[^;]*\b443\b", block)):
                return (path, words, start.end() + named.end(),
                        Path(folder.group(1).strip()))
    stop("I couldn't find a secure website called %s on this server. Nothing "
         "was changed." % host)


def settings(owner):
    """(port, whose park it is)"""
    KEEP.mkdir(exist_ok=True)
    os.chown(KEEP, owner.pw_uid, owner.pw_gid)
    txt = KEEP / "server.txt"
    if not txt.exists():
        name = ""
        while not re.fullmatch(r"[\w][\w '-]*", name):
            name = input("Whose park is it? Type the name you play as: ").strip()
        words = (ROOT / "deploy" / "server.txt").read_text(encoding="utf-8")
        txt.write_text(re.sub(r"(?m)^owner = .*$", "owner = " + name, words),
                       encoding="utf-8")
        os.chown(txt, owner.pw_uid, owner.pw_gid)
    words = txt.read_text(encoding="utf-8")
    return (re.search(r"(?m)^port = (\d+)", words).group(1),
            re.search(r"(?m)^owner = (.*)$", words).group(1).strip())


def delivery(owner):
    """Where reports go. Asked once; Enter at the first question for nowhere."""
    keys = KEEP / "github.txt"
    if keys.exists():
        return
    repo = input("Players' reports can become GitHub issues. Type the private "
                 "repository for them, as name/repository, or press Enter to "
                 "skip: ").strip()
    if not repo:
        return
    token = getpass.getpass("Paste the GitHub key and press Enter. Nothing is "
                            "shown or read out as you paste: ").strip()
    keys.write_text("repo = %s\ntoken = %s\n" % (repo, token), encoding="utf-8")
    keys.chmod(0o600)
    os.chown(keys, owner.pw_uid, owner.pw_gid)


def put(files):
    """Write each file, or take it away if there's nothing to go in it."""
    for path, words in files.items():
        if words is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_text(words)


def change_website(files):
    """Change the website's settings, all of them or none. Gives back what puts
    them as they were. Both files have to go back together: the website can go on
    running with one of them broken, and then not start again after a restart."""
    before = {p: p.read_text() if p.exists() else None for p in files}
    put(files)
    good, why = run("nginx", "-t")
    if good:
        good, why = run("systemctl", "reload", "nginx")
    if not good:
        put_back(before)
        stop("the website's settings didn't pass, so I put the old ones back.\n%s"
             % why)
    return before


def put_back(before):
    put(before)
    if not (run("nginx", "-t")[0] and run("systemctl", "reload", "nginx")[0]):
        stop("PLEASE GET HELP WITH THIS ONE. The website's settings don't pass, "
             "even as they were before. It may be running now and not start again "
             "after a restart.")


def remove(site, words):
    change_website({site: words.replace(LINE, ""), SNIPPET: None})
    run("systemctl", "disable", "--now", "time-for-family")
    run("systemctl", "disable", "--now", CLOCK.name)
    for unit in (SERVICE, DELIVER, CLOCK):
        unit.unlink(missing_ok=True)
    run("systemctl", "daemon-reload")
    print("Done. The park is off the website and has stopped.\n"
          "The park itself is still in %s." % KEEP)


def main():
    args = [a for a in sys.argv[1:] if a != "--remove"]
    where = re.sub(r"^https?://", "", args[0]).rstrip("/") if len(args) == 1 else ""
    if not re.fullmatch(r"[\w.-]+/[\w-]+", where):
        print(__doc__)
        return 2
    if os.geteuid():
        stop("this needs sudo in front of it.")
    host, name = where.split("/")
    site, words, spot, folder = find_site(host)
    if "--remove" in sys.argv:
        remove(site, words)
        return 0

    owner = pwd.getpwuid(ROOT.stat().st_uid)
    if owner.pw_uid == 0:
        stop("this folder belongs to the administrator. It should belong to an "
             "ordinary account.")
    home_before = answer("https://%s/" % host)
    port, whose = settings(owner)

    delivery(owner)

    began = time.time()
    SERVICE.write_text(UNIT.format(root=ROOT, user=owner.pw_name))
    run("systemctl", "daemon-reload")
    run("systemctl", "enable", "time-for-family")
    run("systemctl", "restart", "time-for-family")
    # 401 is the park saying "not without a password".
    for _ in range(60):
        if answer("http://127.0.0.1:%s/ping" % port) == 401:
            break
        time.sleep(1)
    else:
        why = run("journalctl", "-u", "time-for-family", "-n", "15", "-o", "cat")[1]
        run("systemctl", "disable", "--now", "time-for-family")
        stop("the park didn't start. The website wasn't touched.\n%s" % why)
    print("The park is running.")
    DELIVER.write_text(DELIVER_UNIT.format(root=ROOT, user=owner.pw_name))
    CLOCK.write_text(CLOCK_UNIT.format(root=ROOT))
    run("systemctl", "daemon-reload")
    run("systemctl", "enable", "--now", CLOCK.name)

    page = folder / name / "index.html"
    if not page.exists():
        theirs = folder.stat()
        page.parent.mkdir(exist_ok=True)
        page.write_text((ROOT / "deploy" / "page.html").read_text(
            encoding="utf-8").replace("PARK_ADDRESS", where), encoding="utf-8")
        for p in (page.parent, page):
            os.chown(p, theirs.st_uid, theirs.st_gid)
        page.parent.chmod(0o755)
        page.chmod(0o644)

    # If they're broken already, it isn't this that broke them, and this could
    # never tell whether it had put them back.
    if not run("systemctl", "is-active", "nginx")[0]:
        stop("the web server isn't running, so no website here is. The park is "
             "running, but nobody can reach it until that's put right.")
    good, why = run("nginx", "-t")
    if not good:
        stop("the website's settings had a mistake in them before I touched "
             "them, so I left them alone.\n%s" % why)
    with_line = words
    if LINE not in words:
        with_line = words[:spot] + LINE + words[spot:]
        kept = KEEP / ("%s website settings from before.txt" % host)
        if not kept.exists():
            shutil.copyfile(site, kept)
            os.chown(kept, owner.pw_uid, owner.pw_gid)
    before = change_website({
        SNIPPET: NGINX.format(root=ROOT, path="/" + name, port=port),
        site: with_line})
    time.sleep(1)

    found = {"page": answer("https://%s/" % where),
             "park": answer("https://%s/ping" % where),
             "home": answer("https://%s/" % host)}
    if found != {"page": 200, "park": 401, "home": home_before}:
        put_back(before)
        stop("the address didn't answer the way it should, so I put the "
             "website's settings back. %s, and the front page was %s before."
             % (found, home_before))

    print("The website is as it was, and the park answers at %s" % where)
    said = run("journalctl", "-u", "time-for-family", "--since",
               "@%d" % began, "-o", "cat")[1]
    new = re.search(r"Their password: (\S.*)", said)
    print("\nIT WORKED.\n\nIn the game, choose Join someone else's park.\n"
          "Address: %s\nYour name: %s" % (where, whose))
    if new:
        print("Password: %s\nOnce you're in, say: new password for me\n"
              "Then close the game, and come in again with the new one."
              % new.group(1))
    else:
        print("Password: the one you already have.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
