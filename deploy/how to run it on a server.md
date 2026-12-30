# Running a park on a Linux server

## The short way: on a website you already have

If the server already has a secure website on it (nginx and certbot), the park can
share it, at an address like example.com/park. No new name, nothing to install.

1. Copy the game's folder into your own account there, as `time-for-family`.
2. Sign in to the server, and type this, with your website's name:

       sudo python3 time-for-family/deploy/set-up.py example.com/park

It asks whose park it is, sets everything up, checks it, and says whether it worked.
If anything's wrong, it puts the website's settings back. Then:

- Your park is in `time-for-family/user_data`. Copy that folder home for a backup.
- The page people see in a browser is `park/index.html` in your website's folder.
- A newer version: copy the new files over the old ones, then
  `sudo systemctl restart time-for-family`
- Take it off the website, keeping the park: the same command with ` --remove` after it.

The rest of this page is the long way, with a name of its own for the park.

You need a server you can sign in to, a name that points at it (like
park.example.com), Python 3.10 or newer, nginx and certbot. Nothing else: the
park uses only what comes with Python.

Every command here is typed on the server. `park.example.com` stands for your name.

## The first time

1. Make somebody for the park to run as:

       sudo adduser --disabled-password --gecos "" family

2. Put the game there:

       sudo -u family git clone https://github.com/glasswings-lang/time-for-family.git /home/family/tff

3. To bring a park you already have, close it at home first, then copy two files
   from your `user_data` folder into `/home/family/tff/user_data` on the server:
   `server_park.json`, and `server_park.json.people.json` if it's there. The
   second is everybody's passwords. For animals and rooms you made yourself, copy
   the `text` and `types` folders too. Then make them the park's own:

       sudo -u family mkdir -p /home/family/tff/user_data
       sudo chown -R family:family /home/family/tff/user_data

4. Say whose park it is. Change the `owner` line, then save. If you brought a park
   from home, use the same name you play as there:

       sudo -u family cp /home/family/tff/deploy/server.txt /home/family/tff/user_data/
       sudo -u family nano /home/family/tff/user_data/server.txt

5. Start it, now and whenever the server starts:

       sudo cp /home/family/tff/deploy/time-for-family.service /etc/systemd/system/
       sudo systemctl enable --now time-for-family

6. Hear the owner's password (only if they didn't have one yet):

       sudo journalctl -u time-for-family -n 20

7. Give it your name. Put your name in place of park.example.com, then save:

       sudo cp /home/family/tff/deploy/nginx-park.conf /etc/nginx/sites-available/park
       sudo nano /etc/nginx/sites-available/park
       sudo ln -s /etc/nginx/sites-available/park /etc/nginx/sites-enabled/
       sudo nginx -t && sudo systemctl reload nginx
       sudo certbot --nginx -d park.example.com

8. In the game, pick Join someone else's park, and type park.example.com. Then say
   `new password for me`, so the one in step 6 stops working.

Keep the server's firewall shut on 8765. People come in through nginx, and the park
only listens to the server itself.

## Changing the name

Point the new name at the server. Change the one line in
`/etc/nginx/sites-available/park`, then:

       sudo nginx -t && sudo systemctl reload nginx
       sudo certbot --nginx -d the.new.name

Everybody changes the address they join. Passwords and the park stay as they are.

## Changing the port

Change it in `user_data/server.txt` and in the `proxy_pass` line of
`/etc/nginx/sites-available/park`. Then:

       sudo systemctl restart time-for-family
       sudo nginx -t && sudo systemctl reload nginx

Nobody who plays has to change anything.

## Every day

- Is it running: `sudo systemctl status time-for-family`
- Stop it: `sudo systemctl stop time-for-family`. It finishes writing first.
- Start it: `sudo systemctl start time-for-family`
- What went wrong: `sudo journalctl -u time-for-family -n 50`
- A newer version: `sudo -u family git -C /home/family/tff pull`, then restart it.
- "Too many wrong passwords": ten different wrong ones from one place in ten
  minutes. It lets them try again ten minutes later, or when you restart it.

Who can come in is all done in the game: `help people`.

## Reports from players

What players send with "report" is kept in `user_data/reports`. To have each one opened as a GitHub issue, make `user_data/github.txt` with two lines:

    repo = yourname/your-private-repo
    token = a fine-grained token that may only write issues in that repo

Then restart the service.
