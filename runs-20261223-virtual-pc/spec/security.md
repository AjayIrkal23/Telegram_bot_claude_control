# Security of Docketrun Assist (the virtual PC)

Part of [SPEC.md](SPEC.md). The exact messages and formats are in [contracts.md](contracts.md).

## 1. What is protected, from whom

The app gives a whole PC: a terminal there is root (both PCs have the sudo askpass helper and the `docker` group). So every door is treated as a
root login.

| Who | What stops them | What stays open |
|---|---|---|
| Somebody with the unlocked phone | PIN or fingerprint for everything above "look"; after his finger the app stays unlocked on a phone for up to 4 hours (his wish; `unlock_hours`), and in that time whoever holds the phone can open a user terminal, which can become root. A new root terminal and every dangerous action ask again; 10 wrong PINs remove the device; removal in the app, on the PC or from the chat | figures; the chat |
| Somebody with his Telegram account on another device | in the app: no device key there; a new device needs a code from a PC or an approval with PIN from a paired one | **the chat as it is today**: they can switch a PC's Claude login to an account of their own and then open a project, which is a shell on that PC (`bypassPermissions`); GitHub login and Face Guard unlock need no PIN either. The app does not close this (SPEC.md decision 14) |
| Somebody who knows his web name and password (guessed, seen, or typed into a page that only looked like ours) | he can look, not control: the first control from a new browser needs the number on his phone (contracts 25.4). He hears of each new browser at once; "Not me" ends the password. Guessing: 12 characters at least, no known one, at most 300 tries a day from all unknown places | figures, names of PCs, networks, programs and devices, until he taps "Not me". With `web_control` `pin` a page that looks like ours gets name, password and PIN in one go, and that is a terminal with root |
| Somebody with girni's login, at the web login | girni holds the public key of mercy's login and passes for one hour that are good for girni alone; no password, no hash; its own page has no password field, and mercy takes the password only from its own page | they can put a field for the password into girni's page. The address is then girni's, and the app says that no password is asked there |
| Somebody with the bot token (girni holds it) | `init_data` is checked with Telegram's Ed25519 signature (the token cannot forge it); device key; PIN | reads new chat messages, probably fetches files that went through the chat, old ones too (also those of mercy; said in the question before a file goes there), can show a look-alike page. Only a new token ends that |
| A stranger on the internet | the front only forwards to the names of the PCs; the door (Go, memory-safe) serves static files and three sockets; before authentication at most 8 KiB a message, 10 s, 256 sockets, 8 for one address, a quarter kept for addresses he has used. Five messages (`auth`, `pair`, `web_begin`, `web_reveal`, `web_resume`) go on to vpc-root, which only checks and counts them; no command runs for them | finding that a PC is on; making the bot ask him about a browser (one message at a time; after two that he does not answer, new browsers may not ask, section 6). A hole in Go's TLS or in aiohttp would run as the user, which is as good as root, and one in how vpc-root reads those five messages as root. Accepted: versions are pinned and checked at release, and the five messages are tried with broken input (section 8). A system user of its own for the door would leave the agent behind it, which reads the same first message as the user |
| Somebody who controls the Docketrun server or the Coolify login | TLS ends on the PC: they see encrypted bytes and can cut them. With the CAA entry they cannot get a certificate | until the CAA entry stands (`caa` in `config.json`) they could get a certificate and serve a page of their own, which uses the device key and reads the PIN; the app and the docs say so. Such a page could also leave a service worker in the browser that goes on showing it after the entry stands. That is one more reason to set mercy's entry before the phone is connected; who doubts deletes the site's data in the browser and connects anew |
| Somebody who holds the locked phone | notifications show what happened, never a secret; their one button opens the question of Lock everything | the texts on the lock screen; with the kind `forward` also his private messages, therefore it is off at first and says so |
| Somebody with his Telegram session, at his files | nothing goes out through the chat without the unlocked app or a yes there with PIN or fingerprint that ends after an hour at most; what comes in goes into one folder until he has allowed another in the app, never over a file and never with the right to run (contracts 22) | the way over a Claude project opened from the chat, as in the second row |
| Google, Mozilla, Apple, Microsoft (the push services) | every message is encrypted for the browser and filled up to steps of 512 bytes (contracts 19.4) | when the PC sent something to which browser, and the PC's address |
| A colleague on girni (same login), or code already running as the user on a PC | on that PC nothing: the account can become root. girni has its own keys and PIN, and no login on mercy | all of girni. **mercy by a detour**: girni's login holds the key of the Docketrun server (`DOCKETRUN_EC2`) and a GitHub token with admin rights on this repository, so the row above holds for everybody at girni until the CAA entry stands. After it: a change pushed to GitHub, if somebody installs it on mercy unread (install.md 1), and a PIN used on both PCs (keep them different) |

**The PIN protects against somebody who comes in from outside, not against programs that already run on the PC.** This sentence appears in the
app under "This app" and in `vpc/CLAUDE.md`.

## 2. The two doors

- **Telegram** (`/tg/`): the Mini App, opened from the menu button or an inline `web_app` button (never a reply-keyboard button, whose
  `init_data` is empty). Factor 1: Telegram's signed `init_data` for an owner id. Factor 2: a paired device key.
- **Browser** (`/`): no Telegram. To control: factor 1 the paired browser key, factor 2 the passkey (fingerprint or face) or the PIN. To look: name and password, when he has set them (contracts 25); without them nothing is shown
  before the unlock. A new browser comes in only by (a) a one-time code from the PC or a paired device, or (b) an 8-digit number typed, with the
  PIN, on a paired phone. Comparing and tapping "allow" is never enough. (c) With name and password it only looks, and gets control after (a) or (b), once.

mercy accepts only pages from `pc.docketrun.in`; girni accepts both names. So mercy never trusts a page that girni delivers, and girni's own page, which
he needs while mercy is off, never gets mercy's fingerprint token (contracts 7).

## 3. Keys

| Key | Where | Use |
|---|---|---|
| Device key, ECDSA P-256, not extractable | IndexedDB of that browser or Telegram client, one per origin | signs `auth` and every root action |
| Root key, ECDH P-256, per PC | `/var/lib/vpc/root_key.pem`, root 0600; public half pinned by each device at pairing | PIN, passwords and passkey answers are sealed to it |
| Front key, per PC | `agent.json` (PC), mercy's `~/.config/vpc-front` (all), its SHA-256 in the front's environment | lets a PC keep links at the front; nothing else |
| Link certificate | the front's environment; its SHA-256 pinned on each PC | PCs talk only to our front |
| TLS certificate, per PC | `~/.local/state/vpc/certs` (0700) | the page and sockets; Let's Encrypt, renewed by the door |
| Login key, ECDSA P-256, on the login PC only | `/var/lib/vpc/login_key.pem`, root 0600; public half on the PCs that take part | signs the passes with which a signed-in browser may look at another PC for an hour |
| Name and password of the web login | `/var/lib/vpc/login.json` of the login PC, root 0600, as scrypt over both | the browser door, level look |
| Push key, ECDSA P-256, per PC | `/var/lib/vpc/push_key.pem`, root 0600 | signs the requests to the push services. Whoever had it and a subscription could show him false notifications, nothing more |
| Push subscription, per device and PC | the device's entry in `/var/lib/vpc/devices.json`, root 0600; it reaches vpc-root sealed | where and how to encrypt for this browser |

## 4. Rules that every package follows

1. **The PC decides.** Levels, unlock, PIN, refusals and protected names are checked on the PC (vpc-root for `R` and `D`), never only in the app.
2. **One registry.** An action that is not in it does not run. Arguments are validated against it; unknown keys are refused.
3. **No shell text.** Every command is an argument list; `--` before names; names of units, containers, networks, devices and files are looked
   up again on the PC against what the PC itself listed.
4. **Strangers' text is text.** Wi-Fi, Bluetooth, file, process, window, device and printer names, terminal titles and notification texts reach
   the screen only through `textContent`/React text, never `innerHTML` or `dangerouslySetInnerHTML`; in Telegram messages they are
   `html.escape`d; in `vpc devices` output printed with `repr`.
5. **No third party.** Scripts, fonts, icons and Telegram's `telegram-web-app.js` are served by the PC (`vpc/web/public/vendor/`, pinned by
   SHA-256 `baa788a6f686f4238db1b82ce8e76470930af7411b18b521ebb95a2c1480a267`; a build step fails on a mismatch). CSP as in contracts 4.
6. **Nothing secret in a URL, a log or the chat.** No PIN, password, token, `init_data`, key stroke, clipboard, screen picture or file content.
   One-time `/dl/` and `/up/` tokens are the only secrets in a path, live 60 s (upload: until done) and are never logged.
7. **Secrets on the PCs stay masked:** process command lines (`user:pass@`, `--password x`, `TOKEN=x` patterns) are masked before they are sent;
   `pm2 jlist`, `docker inspect`, unit `Environment=` and `systemctl cat` are never sent.
8. **Pasted text** is stripped of control characters except newline and tab in the app and again on the PC; more than one line asks first.
9. **The terminal**: xterm.js has no clipboard and no attach addon; OSC 52 reads are ignored, writes only fill a "Copy" button that shows the
   text; links open only after the whole address is shown, `http(s)` only; titles are text; `windowOptions` stays empty.
10. **Root service**: `vpc-root` runs only root-owned code under `/opt/vpc` with `/usr/bin/python3 -I -B`, never from the repository or a venv, and
    only programs from `/usr/bin` and `/usr/sbin` (mercy's `fd` lies in the home folder); it never calls `sudo`; it accepts only the configured
    uid on its socket, and uid 0 for `sudo vpc`; every verb is fixed; child processes get a clean environment.
11. **Held input is released** on disconnect, lock, child exit and 2 s of silence.
12. **Nothing irreversible without saying what happens**: held button, PC name, the consequence (contracts 10.3 texts).
13. **vpc-root calls two kinds of address and no other**: Telegram's Bot API and the four known push services (contracts 19.4), over checked TLS, without proxy or
    redirect. The address of a subscription is checked when it is stored and again before each request. No other part of the program may hand it an address.
14. **A notification and an address only open a page.** Neither runs an action, and `navigate` is built by vpc-root from the page id, never taken from outside.
    The page treats what a service worker or the address hands it as a stranger's text: a page id it knows, or Home.
15. **The service worker keeps no page and no script** (contracts 20.2), so a repaired version arrives at the next opening.
16. **A file from outside stays a file**: its name is made safe by `clean_name`, it is not opened, unpacked, previewed or run, and it gets no right to be run (contracts 22.3).
17. **The token of the bot** is read by the agent only at the moment when a file goes to the chat, from the bot's own `.env`, and never stands in an address that is logged, an error or an answer.
18. **The editor runs nothing.** No call of git may start a program that a repository names in its own settings (contracts 23.3), and no file is formatted, checked or run because it is opened. A save never goes over a version that he has not seen (23.1).
19. **Drafts** of unsaved text lie in clear on the device, as the app's own database, because it has to work while the PC is away. Never of a file that the PC calls `secret` (contracts 23.1), never as root, never in a browser that is "Only for today"; they go when
    the PC removes the device, and are shown only behind the unlock. Exception in the editor (P20): when the app locks itself, unsaved text without secrets stays on the screen; text of files that hold secrets leaves it, and after "Lock everything" every
    text does. It stays in memory until the page is closed, and the page says so.
## 5. Rate limits and lock-outs

Numbers in contracts 3 (front), 4 (door), 5 (sockets, web pairing) and 7 (PIN). They are part of the strength of the 8-digit number and of
the PIN, not only comfort. All counters that protect a secret survive a restart.

## 6. Lock everything

- One thing under one name: **Lock everything** in the app, on the chat's Status page, on a message and as `/lock`; at a PC `vpc lock`, for that PC.
  From the app and the chat it works on **every PC that answers**, also from a button that came from one PC: each ends every unlock, screen, input,
  terminal view, transfer and push subscription; fingerprint tokens die; held keys are released. From then on the chat rings again, and a phone gets
  notifications only after its next unlock. Programs and terminals keep running and need an unlock to be seen again.
- **Turn off Docketrun Assist** (app, chat; `vpc off` at the PC) is for one PC: the same as Lock everything there, and then its door drops the links and
  stays off until `sudo vpc on` at the PC, which a Claude session there can run too. Programs and terminals keep running, and the other PC goes on;
  when it is mercy that is off, girni opens on its own page, to which the chat's buttons then lead (ui-chat.md 1).
- **Closing the browser door** (app, chat) keeps every browser out, connected ones too, until he opens it in the app; the Telegram door stays open. What
  strangers do can only stop new browsers from asking (contracts 5.3).
- Lost phone: end its session in Telegram (Settings, Devices), lock everything, remove the device (app; `sudo vpc remove <id>`; chat: Paired devices).
  Ending the Telegram session alone does not remove its key.

## 7. Command `vpc` (on the PC, `sudo` for everything that grants)

`vpc status` (on or off, devices, browser door and, from the agent's `ctl.sock`, the links to the server) · `vpc lock` · `vpc off` · `sudo vpc on` ·
`sudo vpc pair [--screen]` (prints the 26-character code, with `--screen` also as a critical desktop notification of "Docketrun Assist" through `notify-send` of the
configured user; with `qrencode` installed also a QR picture) · `sudo vpc pin` (typed twice, no echo) · `sudo vpc devices` · `sudo vpc remove <id>` ·
`sudo vpc log [--verify]`. `status`, `lock` and `off` work without sudo for the configured user (they only look or take away). Apart from the links, all
of it is the op `admin` on vpc-root's socket (contracts 8).

## 8. Checklist before it goes live (tests of the packages and of [tests.md](tests.md), the last five by hand)

- [ ] The pages send the headers of contracts 4; a request with `Upgrade: h2c` gets no 101; `permessage-deflate` is not accepted.
- [ ] A socket with a foreign or missing `Origin` gets 403; an unknown server name at the front is closed.
- [ ] A 9 KiB first message closes the socket; 500 idle sockets leave memory flat. Broken, cut and random input in each field of the five messages
      that a stranger can send to vpc-root (section 1): only refusals, vpc-root goes on, no message in the chat.
- [ ] Changed field, other user, old date, forged HMAC and missing device key: all refused.
- [ ] A second Telegram session sees only pairing; every action is refused.
- [ ] 20 parallel wrong PINs: at most 5 are checked, then the pause; the count survives a restart.
- [ ] A replayed or altered signed action and a replayed seal are refused.
- [ ] 1000 browser-pairing requests produce one question message and no approval; a wrong number is refused; 3 wrong stop the asking, and a connected
      browser still gets in.
- [ ] Unknown action, extra argument, protected unit through the plain action, girni's SSH, stop or mask of NetworkManager or `user@1000` by any
      action, removing `network-manager`, a signal to girni's terminal server or into a CVAT container without the PIN: refused by vpc-root.
- [ ] Upload names `../x`, `/etc/x`, NUL byte, a link as target: refused. Another file of the same name over a leftover part: starts at 0.
- [ ] No text pasted into a root terminal and no file content in the audit log.
- [ ] A Wi-Fi, file, process and window name `<img src=x onerror=alert(1)>` shows as text everywhere.
- [ ] A subscription for `https://127.0.0.1/…`, `http://…`, `https://fcm.googleapis.com.example.net/…`, `https://fcm.googleapis.com:8443/…`,
      `https://x@fcm.googleapis.com/…` or another path of Google is refused, and so is one that was written into `devices.json` by hand; a redirect of a push
      service is not followed.
- [ ] After Lock everything, Remove and Turn off no request goes to a push service; the audit log and the journal hold no endpoint, no `auth` and no text of a
      notification.
- [ ] Web login: wrong name and wrong password give the same answer in the same time; 60 wrong ones an hour from many addresses do not keep out his known browser, nor code and number; a seal handed in with another key, on another nonce or a second time is refused; name and password stand in no log of the
      agent, the door, the front or `journalctl`.
- [ ] With the right password alone: no action above look, no PIN try, no passkey, no fingerprint, no push subscription; with it 20 wrong PINs change nothing for his other devices.
- [ ] A pass for girni is refused by mercy, for another key, after an hour, and when it was signed by girni's own key; `login` is refused by girni and from girni's page.
- [ ] A repository whose own `config` names programs (`core.fsmonitor`, `filter.x.clean`, `textconv`, `diff.external`, one through `include.path`) is opened, listed, searched and compared: none has run, and `.git/index.lock` was never made.
- [ ] An open `.env`, a private key and a file with a token leave nothing in `vpc-drafts-<pc>`; after Remove no draft is left on the device.
- [ ] Network cut while Shift is held: released within 2 s.
- [ ] `namei -l /opt/vpc` shows only root; `ss -ltnp` on both PCs shows no new listening TCP port.
- [ ] The token and PIN never appear in `journalctl` of the three services.
- [ ] `go run golang.org/x/vuln/cmd/govulncheck@latest ./...` in `front` and `vpc/door` and `uvx pip-audit -r vpc/requirements.txt` report nothing
      that touches this code.
- [ ] `security-sentinel` and `santa-reviewer` read the finished diff; open serious findings block the deploy.
