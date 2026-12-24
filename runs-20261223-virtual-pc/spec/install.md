# Installation, release and the way back

Part of [SPEC.md](SPEC.md). Package "chat, installation, end-to-end". Paths and settings files: [contracts.md](contracts.md) 2.

## 1. `vpc/install.sh` (run on mercy from the working copy)

`./vpc/install.sh` installs or updates this PC; `./vpc/install.sh <name>` does the same on another PC of `vpc/pcs.json` over ssh (the address from
`PCS`), today girni. It is idempotent, prints each step, stops on the first error, and uses `SUDO_ASKPASS=~/.claude/scripts/sudo-askpass.sh sudo -A`
for root steps. `--dry-run` prints every command and changes nothing. The bot's settings (`TELEGRAM_BOT_TOKEN`, `ALLOWED_USER_IDS`, `PCS`,
`PROJECTS_ROOT`) come from the `.env` of the bot that runs on that PC: `BOT_ENV`, by default `~/CODE_FILES/Telegram_bot_claude_control/.env`, on girni
the folder in `PCS`.

It installs what lies in mercy's working copy. A change that came in through GitHub is read before that (`git log -p`), because girni's shared login
may push to this repository, and what is installed here runs as root.

**Keys, once, before the server and the PCs:** `./vpc/install.sh front-keys` makes in `~/.config/vpc-front/` (0700, files 0600, existing ones are
kept) the link certificate (self-signed ECDSA P-256, `CN=vpc-link`, 10 years), one front key per PC of the list (`openssl rand -hex 32`), `server.env`
with the server's `PC_KEYS` (the hashes of the keys), `LINK_CERT` and `LINK_KEY`, and `labels.txt` with the server's labels (section 2). So the server
knows girni before girni is installed and is set up only once. Without this folder a PC is not installed.

1. **Build** (on mercy only): `npm ci && npm run build` in `vpc/web` (its last step writes `.br` and `.gz` beside every script, style and page over 1 KB, with Node's own `zlib`) (fails when `public/vendor/telegram-web-app.js` does not have the SHA-256
   of security.md 4); `CGO_ENABLED=0 GOTOOLCHAIN=go1.26.12 go build -trimpath -o vpc-door .` in `vpc/door`. For girni the built `web/dist`, the
   door binary and `vpc/` are copied with rsync. The build number is that of the first entry in `vpc/changes.json` (contracts 20.3). When this number is installed
   already and the files would not be the same (`config.json` does not count), the installer stops: "Write what is new into vpc/changes.json first." Otherwise
   an open app would never hear of the new version.
2. **Is this PC one of ours?** Ubuntu 22.04, 24.04, 26.04 or 26.10 (`/etc/os-release`; the list is `SUPPORTED` in the script, test-machines.md 1), amd64, systemd, a user with
   sudo. Anything else: one sentence, nothing changed. Then the **packages**, nothing upgraded. mercy and girni have everything but these: `gstreamer1.0-nice gstreamer1.0-plugins-bad gir1.2-gst-plugins-bad-1.0` (both PCs, only for the direct path of the
   screen):

   ```bash
   LC_ALL=C apt-get -s install --no-upgrade <names>        # stop when a line begins with Remv or the summary does not say "0 upgraded"
   sudo -A apt-get install -y --no-upgrade <names>
   ```
   The names in the `Inst` lines of the first command are what is really new. They are appended to `/var/lib/vpc/packages.txt` between the two
   commands, and only they go away again. mercy has them since 23 December, 06:33: the lead installed them for package P5, and their 34 names stand in
   that file, which the installer keeps. On girni 2 are new, because it already has `plugins-bad`.

   A fresh Ubuntu lacks more. The installer asks `dpkg` for each name of these two lists and installs what is missing in the same way:
   - always: `python3-cryptography python3-venv tmux iw curl`;
   - with a desktop (GNOME Shell is installed): `python3-gi libnotify-bin pulseaudio-utils ffmpeg poppler-utils gstreamer1.0-pipewire gstreamer1.0-plugins-base
     gstreamer1.0-plugins-good gstreamer1.0-plugins-ugly gir1.2-gst-plugins-base-1.0` beside the three above, and for a session on X11 `gir1.2-wnck-3.0`.

   A server without a desktop gets only the first list; screen, windows and desktop settings are then greyed with "This PC has no desktop." `ripgrep`, `fd-find` and `qrencode`
   are used when they are there and never installed.
3. **Files** into `/opt/vpc` (root, not writable by the user): the `vpc/` package with its data (`pcs.json`, `common/term.tmux.conf`), `web/`,
   `door/vpc-door`, and the bot's `agent.py`, `account.py`, `github.py`, `history.py`, `sessions.py`, `projects.py`, `face_guard.py` and `chatfiles.py`; `/usr/local/bin/vpc`, `/var/lib/vpc`, `/var/log/vpc`. In `web/`
   `manifest.webmanifest` is this PC's own of `manifests/` (contracts 20.1). Everything is first put together in `/opt/vpc.new`; then the present `/opt/vpc` becomes
   `/opt/vpc.before` (one version is kept) and the new one takes its place, so that nobody ever gets half of each.
4. **Settings**, names, hosts and `shared` from `vpc/pcs.json`: `/etc/vpc/root.json` (owner ids from `ALLOWED_USER_IDS`, bot id = number before `:` in
   the token), `/etc/vpc/bot.env` (the token), `~/.config/vpc/agent.json` with `front.key` and `front.cert_sha256` (of the DER certificate) from
   `~/.config/vpc-front/`, with the `wake` addresses of the other PCs and with `bot` (the path of the bot's `.env`, its `CLAUDE_CMD` and `GITHUB_SCOPES`), and
   `/opt/vpc/web/config.json` (without these addresses). `projects_roots`
   is the bot's `PROJECTS_ROOT`, split at `:` (girni: `~/Documents/CODE_FILES` and `~/Documents`), and `~/CODE_FILES` only when that is unset.
   Existing files are kept and only missing keys are added. Written anew at every run: `build` and `changes` (from `vpc/changes.json`), `pcs`, `wake` and `caa` (whether `resolvectl query --type=CAA
   <host>` names this PC's ACME account).
5. **PIN** (mercy): when `~/.config/claude-rc-bot/pin.json` exists and `/var/lib/vpc/pin.json` does not: copy it to the root-only file, check it
   can be read by vpc-root, then delete the user's copy. girni has none; it stays closed above "look" until he sets one.
6. **Agent venv**: `$(readlink -f .venv/bin/python) -m venv ~/.local/share/vpc/venv` with the Python of the bot on that PC (mercy 3.12, girni 3.10, elsewhere Ubuntu's own up to 3.14), then
   `pip install -r vpc/requirements.txt` (`aiohttp==3.14.5`, `dbus-fast==5.0.26`, `pulsectl==24.12.0`, `httpx==0.28.1`; vpc-root uses only
   Ubuntu's `python3-cryptography`, which both PCs have).
7. **Units**: `vpc/systemd/vpc-root.service` → `/etc/systemd/system/` (`ExecStart=/usr/bin/python3 -I -B /opt/vpc/vpc/root/main.py`,
   `Description=Docketrun Assist: root service`, `Restart=always`, `RuntimeDirectory=vpc`, `RuntimeDirectoryPreserve=yes` (else systemd removes `/run/vpc/term.sock` at every restart, and root
   terminals run on that nobody can reach), `StateDirectory=vpc`, `LogsDirectory=vpc`, no sandbox options that would cage its root
   terminals); `vpc/systemd/vpc-agent.service` → `~/.config/systemd/user/` (`ExecStart=%h/.local/share/vpc/venv/bin/python
   /opt/vpc/vpc/agent/main.py`, `Description=Docketrun Assist: service of the user`, `Restart=always`, `WantedBy=default.target`; linger is already on). Enable both and start them, or restart them after
   an update. And one drop-in for the bot, `/etc/systemd/system/claude-rc-bot.service.d/vpc.conf` with `[Unit]` and `After=user@<uid>.service`: at a shutdown the bot then ends
   Claude's sessions cleanly before the user's services, among them one that the app may have started, are stopped (contracts 21). It takes effect without a restart of the bot.
8. **GNOME extension** (where the session is Wayland, so mercy; girni needs none), the build for its GNOME: copy to `~/.local/share/gnome-shell/extensions/virtual-pc@docketrun/` (its shown name is "Docketrun Assist"), add to
   `org.gnome.shell enabled-extensions`. GNOME loads it at the next login; until then the pages Windows and Clipboard say so.
9. **Does it work?** Within 60 s after the start: `vpc status` says that it is on and has links; `https://<host>/healthz` says `ok`; `/config.json` names the
   new build; and the page starts: `google-chrome --headless=new --user-data-dir=$(mktemp -d) --virtual-time-budget=15000 --dump-dom https://<host>/`, run on
   mercy also for girni, holds `data-started` (with `--staging` it gets `--ignore-certificate-errors`). If one of these fails and there is a
   `/opt/vpc.before`, the installer goes back to it by itself, says which one failed, and ends with an error. By hand the same is
   `./vpc/install.sh --back [name]`, which any Claude session on mercy can run: it changes the two folders round, runs step 6 with the requirements of that
   version and starts the services anew. Settings, devices, PIN and keys lie elsewhere and stay; a version reads what a newer one has added to them
   without falling over it.
10. **The bot** of this PC is restarted (its main process is ended and systemd starts it again, as `deploy.sh` does; Claude sessions go on). It finds
    `agent.json` now; the one that listens sets the menu button of the chat to its page, on mercy `https://pc.docketrun.in/tg/`, and offers `/status`
    and `/lock` (ui-chat.md). Not with `--staging`.
11. Print what to do next: `vpc status`, `sudo vpc pair`.

`--staging` lets the door use Let's Encrypt's test directory (section 2). The first run without it changes `acme.directory` to the real one and empties
the door's cache, because it holds only test certificates. A run that finds the real directory already set never touches the cache: it holds the
account that the CAA entry names.

`vpc/uninstall.sh [girni]`: stop and remove both units and the drop-in of the bot, the extension entry, `/opt/vpc`, `/opt/vpc.before`, `/usr/local/bin/vpc`, the venv, `~/.config/vpc`, set the menu
button back to Telegram's own (Bot API `setChatMenuButton`; the address with the token goes to `curl` on stdin), restart the bot, and remove exactly
the packages of `packages.txt`; `/var/lib/vpc`, `/var/log/vpc` and `/etc/vpc` stay unless `--purge`.

## 2. The server (he approved this app on 23 December; nothing else on it changes)

**Trial, beside the first waves** (the lead; he said yes to it on 23 December, 06:57). It needs no code of ours, no commit and no push. The name
`pc.docketrun.in`, which answers 503 today, leads to it for some minutes. Because the permission gate asks for his word "delete" before the throwaway
app may be removed again, the lead has that word before he creates it. Everything rests on two things that nobody has seen on the real server yet:

- *Its Traefik passes TCP on by name.* In the new project `virtual-pc` a throwaway app: `POST /applications/dockerfile` with the `server_uuid` below,
  `environment_name` `production`, name `vpc-trial`, `ports_exposes` `8443`, `health_check_enabled` false, `instant_deploy` false and `dockerfile` =
  base64 of these lines (tried on mercy); then the `PATCH` below with the same labels except the `proxyprotocol` line, and the deploy.

  ```
  FROM alpine:3.24
  RUN apk add --no-cache openssl && openssl req -x509 -newkey rsa:2048 -nodes -keyout /k.pem -out /c.pem -days 2 -subj /CN=vpc-trial
  EXPOSE 8443
  CMD ["openssl", "s_server", "-accept", "8443", "-cert", "/c.pem", "-key", "/k.pem", "-www"]
  ```
  It works when `openssl s_client -connect pc.docketrun.in:443 -servername pc.docketrun.in </dev/null` on mercy shows `CN=vpc-trial` and
  `https://cloud.docketrun.in` and one other app answer as before. The trial app is deleted in any case.
- *Coolify may read the private repository.* `GET /github-apps`, then `GET /github-apps/<id>/repositories` must list
  `Telegram_bot_claude_control`. If it does not, only he can add it (`github.com/settings/installations/171392417`), and it joins what waits for him.

If passing on does not work there, PCs, door and app stay as they are and the building goes on; the report then puts two ways to him: the same router in
a file of the server's proxy (`/data/coolify/proxy/dynamic/`, a change to production), or a small server of its own for the two names.

**Image** (`front/Dockerfile`): `golang:1.26.12-alpine` builds (`CGO_ENABLED=0 go build -trimpath -o /vpc-front .`), the final stage is
`alpine:3.24` with a user of its own (uid 10001) and `EXPOSE 8443`. It must not be `scratch` or distroless: Coolify runs the health check with
`curl` or `wget` **inside** the container; those two have neither, Alpine has `wget`. `front/check-image.sh` builds the image, starts it with a
throwaway certificate, calls `/healthz` with `wget` inside the container, prints `ok` and leaves nothing running.

**App** on the Docketrun Coolify (`https://cloud.docketrun.in/api/v1`, token loaded as `~/CODE_FILES/DOCKETRUN_EC2/CLAUDE.md` says, never printed), in
the project `virtual-pc`: `POST /applications/private-github-app` with `server_uuid` `rwuektkcgdxt1vre1rw7zsii`, `github_app_uuid`
`tbatupzeitrft1tmvq7qsht7`, repository `AjayIrkal23/Telegram_bot_claude_control`, branch `main`, `build_pack` `dockerfile`,
`base_directory` `/front`, `watch_paths` `front/**`, name `vpc-front`, `ports_exposes` `8443`, `health_check_enabled` true, `health_check_path`
`/healthz`, `health_check_port` `8080`, `limits_memory` `256m`, `limits_cpus` `1`, `instant_deploy` false, `autogenerate_domain` false, **no
`domains`**. Then `PATCH`: `is_container_label_readonly_enabled` false, `is_auto_deploy_enabled` false, `custom_labels` = base64 of
`~/.config/vpc-front/labels.txt`, one `HostSNI` per PC of the list:

```
traefik.enable=true
traefik.tcp.routers.vpc.entrypoints=https
traefik.tcp.routers.vpc.rule=HostSNI(`pc.docketrun.in`) || HostSNI(`pc-girni.docketrun.in`)
traefik.tcp.routers.vpc.tls.passthrough=true
traefik.tcp.routers.vpc.service=vpc
traefik.tcp.services.vpc.loadbalancer.server.port=8443
traefik.tcp.services.vpc.loadbalancer.proxyprotocol.version=1
```
and the environment of `~/.config/vpc-front/server.env` (not build time). Never `HostSNI(`*`)`: it would take over every site of the server. Never a
`domains` entry for these names, not even for a trial: the server would get a valid certificate for them and keep it up to 90 days.
Deploy by `POST /deploy?uuid=…`. The port is not mapped to the host.

Checks before a PC is installed: Coolify shows the app healthy; `https://cloud.docketrun.in` and one other app of the server still answer as before;
no other app of the server serves a certificate that covers these names (a browser could then reuse that app's HTTP/2 connection for the PC). With
mercy installed: `curl -s https://pc.docketrun.in/healthz` says `ok`, and `openssl s_client -connect pc.docketrun.in:443 -servername
pc.docketrun.in` shows mercy's Let's Encrypt certificate.
Way back: stop the app in Coolify (its labels go with the container). Nothing else depends on it, and the chat keeps working.

**Certificates:** the first start of each door uses the staging directory (`https://acme-staging-v02.api.letsencrypt.org/directory`,
`install.sh --staging`) until a browser reaches the page; then the real one (it allows only 5 failed checks an hour and 5 copies of a certificate a
week).

**DNS, his step (BigRock, about ten minutes):** after a PC's first real certificate `vpc-door --account` prints its account URL; the lead writes the lines
for him, ready to copy. mercy's two are best set before he types the PIN in the app for the first time (SPEC.md decision 2), girni's after girni:

```
pc        A    51.21.151.81
pc        CAA  0 issue "letsencrypt.org; validationmethods=tls-alpn-01; accounturi=<mercy's account URL>"
pc-girni  A    51.21.151.81
pc-girni  CAA  0 issue "letsencrypt.org; validationmethods=tls-alpn-01; accounturi=<girni's account URL>"
```
(A CAA record for `pc` ends the wildcard for that name, so the A record must be added with it.) Afterwards run `install.sh` once more on that PC: it
finds the entry and the app drops its warning. Then look at the public list of certificates (`https://crt.sh/?q=pc.docketrun.in`): one that is not
ours was issued before the entry, stays valid until it ends, and is reported to him at once.

## 3. Order of the release

The chat panel runs on both PCs since 23 December, 06:57, from `~/CODE_FILES/Telegram_bot_claude_control` on mercy and its copy on girni. The bot
before it lies in `~/.cache/bot-before`, is in no commit and stays as it is. The running folder is also repaired directly while this is being built.
So before wave 2, before P12, before the commit and before step 5 the lead compares it with the working copy (`diff -rq`, without `.env .venv .git
.claude __pycache__ node_modules dist`) and carries over what is newer in it.

1. The table is green in every column of the machines (test-machines.md 7), the rounds of SPEC.md 11 have ended, and the run on the real mercy (tests.md 3) is green.
2. Commit and push from the working copy `~/.cache/bot-next` (its remote is the bot's GitHub repository; its `.venv` link stays out). He allowed one
   push, "after the virtual pc". Steps 3 to 5 run from there too.
3. `./vpc/install.sh front-keys`.
4. The server (section 2). He approved it ("you can use the docket run coolify"), and the front has to run before a PC can be reached.
5. mercy, first the bot, then the app:
   - copy the running folder to `~/.cache/bot-before-vpc` (a new name; stop when it exists), copy the working copy over the running folder (without
     the names above), and in it `git fetch && git reset origin/main`, which changes no file. mercy's bot can go alone: until girni has the same,
     girni's pages show no button of the virtual PC, and girni's bot, if it takes over, answers one with "That button is from before.";
   - `./vpc/install.sh --staging`, the page loads, `./vpc/install.sh` (its step 10 starts the bot with its new code), look at the journal;
   - the lead checks section 4 as far as it goes without the PIN: a browser connects with a code from `sudo vpc pair` under the name "Check of the
     installation" (this sends him one message), sees the unlock sheet and is removed again with `sudo vpc remove`;
   - then the column **mercy** of the table (test-machines.md 7, step 5), for every row that can be put back.

   **From here `https://pc.docketrun.in`, the menu button and the buttons on mercy's page of the chat open mercy.** Way back: `./vpc/uninstall.sh`;
   the bot is then as before, and `~/.cache/bot-before-vpc` copied back brings its old code too.
6. He, best in this order: mercy's two DNS entries (section 2), after which the lead runs `./vpc/install.sh` again; then his phone (menu button; the
   code from `sudo vpc pair`, which any Claude session on mercy can run for him), his PIN, and tests.md 4. The phone does not have to wait for the
   entries, but until they stand, somebody at girni's shared login can show him a forged page under mercy's address (SPEC.md 9). Then, on the phone, the
   app of its own: open `https://pc.docketrun.in` in Chrome (iPhone: Safari, and install before connecting), "This app", Install, connect it with a code
   from the app inside Telegram, switch notifications on, send the test. When it suits him, one
   log-out at mercy itself: the pages Windows and Clipboard start then (section 1, step 8).
7. girni, after one word from him (SPEC.md decision 1). If he gave it before, this follows step 5 at once:
   - `./deploy.sh` in the running folder on mercy brings girni's bot to the same state and restarts both; look at both journals;
   - `./vpc/install.sh girni` the same way as step 5, and the run on the real girni (tests.md 3);
   - he connects girni from the app, sets girni's PIN, connects girni's own page once (ui-shell.md 4.1), so that girni can be reached while mercy is
     off, and adds girni's two DNS entries.

A step that a permission gate refuses waits for his word; nobody goes around it.

## 4. After installing, on each PC

`systemctl --user status vpc-agent`, `systemctl status vpc-root`, `vpc status` (links to the front: 6 idle), `journalctl` of both without
errors, `ss -ltnp` shows no new listening TCP port, the page loads through the front, pairing works; with the PIN: unlock works, a terminal runs
`id`, the screen shows each monitor (the capture itself was tried before, tests.md 3), `vpc lock` closes everything and `sudo vpc on` is not needed after
it; after `sudo systemctl restart vpc-root` a root terminal that was open is still in the list.

## 5. What can lose data or money

- Permanent delete, emptying the trash, package removal, user deletion: held button plus PIN where `D`, and the list of what goes first.
- Screen traffic through the server, out of AWS Stockholm at 0.09 USD a GB: 0.7 GB an hour on the phone (1.5 Mbit/s), 1.8 GB on a computer (4 Mbit/s),
  so 0.06 and 0.16 USD an hour of moving picture; a still screen sends almost nothing. The first 100 GB a month are free for the whole AWS account,
  whose other apps use about 70. File downloads through the server count too. Nothing caps it; streams stop when the app is hidden, when
  acknowledgements stop, and when the app unlock ends, and a direct WebRTC path uses no server traffic. No paid service is added.
- Speed tests use mobile or office data (about 160 MB on mercy, 460 MB on girni a run).

## 6. One more PC

He wants this wherever he installs the bot. The code takes the PCs from `vpc/pcs.json`; nothing else names them except the list of girni's programs that
colleagues need (contracts 10.2). For a further PC:

1. The bot runs there first (its `CLAUDE.md`, "First setup of a PC"), with its name and address in `PCS`.
2. An entry in `vpc/pcs.json`: name, host `pc-<name>.docketrun.in` (the wildcard DNS covers it), letter, shape, place, colours, `shared: true` when
   others use it, and `wake` when a port of it has `Wake-on: g`. Things there that need protection of their own get rows in `protect.py`.
3. `./vpc/install.sh front-keys` makes its key and writes `server.env` and `labels.txt` anew; both go to the server app, which is deployed again (his word,
   because it is production).
4. `./vpc/install.sh <name>`, then once more on every other PC, because the app and the CSP list them all.
5. He connects it from the app and sets its PIN, and adds its two DNS entries.
