# How the virtual PC can be safe (study a10, 23 December 2026)

**Verdict on today's code and machines: two high faults must be closed before the app ships (faults 1 and 2), because each goes around any PIN.**
A third point decides how much the PIN is worth: on both PCs any program running as the user can already become root (fault 3).

## Recommended way
1. Telegram is one factor, a **paired device** is the second. A device is paired with a one-time code shown on the PC.
2. The PC checks `initData` with Telegram's **Ed25519 signature**, not with the bot key.
3. Phone and PC talk through a WebCrypto channel that ends on the PC. The relay forwards bytes and holds no secret.
4. A PIN per PC (on phones replaced by the fingerprint) unlocks it. Changes of identity ask again.
5. Root work runs in a small root service (`rootd`) with its own PIN store, device list, audit log and notices. The user service (`pcd`)
   never calls sudo. `pcd`, `rootd` and the `vpc` command are new programs that the builder writes.
6. The chat loses every action that changes who controls a PC.

## Proven with commands (trial code: `/tmp/claude-1000/s/913393529009/scratchpad/scripts/`, may vanish at a reboot)
```
python3 initdata_check.py        (mercy; girni: ssh docketrun@192.168.29.133 'python3 -I -' < initdata_check.py; same output)
  Telegram-signed test vector, Ed25519, production key        -> accepted
  other bot id / test key / user id changed                   -> refused: bad signature
  second "user" field / 2 h old with 1 h limit / not owner    -> refused
  forged by a holder of the bot token, HMAC check             -> ACCEPTED
  the same forgery, Ed25519 check                             -> refused
node vpc_phone.mjs               (node as the phone, Python `cryptography` as the PC; vpc_phone_girni.mjs runs the PC side on girni)
  private device key can be exported                          -> no, InvalidAccessError
  wrong pairing secret, or the secret a second time           -> refused
  handshake and a command                                     -> ready, ok
  same command again / one bit changed / recorded login again -> refused (InvalidTag)
  relay puts in its own key                                   -> phone refuses the signature
python3 scrypt_time.py           n=2^17 r=8 p=1: mercy 256 ms, girni 373 ms; without maxmem: "memory limit exceeded"
TOTP with hmac and struct only   three RFC 6238 vectors match
SUDO_ASKPASS=~/.claude/scripts/sudo-askpass.sh sudo -k -A id -u   -> 0 on both PCs, nothing typed
docker version                   answers without sudo on both (29.10.0, 29.1.3)
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=none docketrun@192.168.29.133 -> "Permission denied (publickey,password)"
gh auth status                   girni: token in ~/.config/gh/hosts.yml, scopes delete_repo, gist, read:org, repo; mercy: keyring
gh api user --jq .id             same account on both; `gh repo view`: this repo PRIVATE, ADMIN
chat_takeover_check.py           real handlers, claude replaced by a recorder: tap "Switch account", send an e-mail and a code
  -> account.start('intruder@example.org') and account.submit run, "mercy is logged in"; no further factor is asked
```
Read in source, not run: core.telegram.org/bots/webapps, `telegram-web-app.js`, Telegram Android (`BotBiometry.java`,
`BotWebViewContainer.java`), tdesktop (`attach_bot_webview.cpp`, `bot_attach_web_view.cpp`), telegram-tt (`useWebAppFrame.ts`, `iframe.ts`),
tweb (`webApp.tsx`). Test vectors: `init-data-golang`. The two root checks left the normal sudo log lines.

## Threat model
| Who gets in | What stops it | What is left |
|---|---|---|
| Stolen unlocked phone | PIN or fingerprint beyond `look`; 10 wrong PINs revoke the device; revoke from chat or PC | `look` data; the chat; the Claude app on that phone, which already is a shell on the PCs |
| Stolen Telegram session on another computer | No device key there; pairing needs a code from the PC; risky chat actions moved into the app | Status, `/lock`, whatever the chat still offers |
| Leaked bot key | Ed25519 (forgery fails, proven); device key; PIN | It reads new messages, deletes notices, silences the chat, and can show a look-alike page that asks for a pairing code and PIN. Revoke in BotFather |
| Person on girni with the same login, or any code running as the user (also a Claude session fed a hostile text) | Nothing today (fault 3). girni has no key to mercy, pairs on its own, gets its own PIN | All of girni: bot key, GitHub token, add a device, watch and type. mercy through GitHub (fault 2) or a reused PIN |
| Taken over relay | The channel ends on phone and PC; pinned keys; record counters | Drop or delay, see timing, sizes and which PC is online |
| Taken over server that serves the page | Nothing completely. A separate page host, manual deploys, CSP and chat notices reduce it | The next opening runs the attacker's script: it gets the PIN and can use the device key while open |
| Hostile page or link | Another origin cannot read the key; the PCs open no TCP port; `startapp` and `#` only choose a screen; CSP and `textContent` | A look-alike page that the owner is talked into using |
| Replay | New keys and nonces per connection, hidden counters, one-time pairing code, single-use TOTP, chat buttons that expire | None found |
| Guessed PIN | Accepted only from a paired device inside the channel; scrypt; counted before checking; lock-out | 10 tries per stolen device, 20 per PC and day |
| Bug in a parser | Relay admits only the owner's signed `initData`; PC parses one small fixed message before the signature check; JSON with a schema; no shell; fixed root actions | Bugs inside `cryptography`, `websockets`, xterm.js; keep them current |

## Design

### initData on the PC (sent inside the first encrypted record, never in a URL)
```python
p = parse_qsl(raw, keep_blank_values=True, strict_parsing=True)      # len(raw) <= 4096; len(dict(p)) == len(p)
d = dict(p); sig = d.pop("signature"); d.pop("hash", None)
msg = f"{BOT_ID}:WebAppData\n" + "\n".join(f"{k}={d[k]}" for k in sorted(d))       # values as decoded, never re-serialized
Ed25519PublicKey.from_public_bytes(bytes.fromhex("e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d")).verify(
    base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)), msg.encode())
assert -60 <= time.time() - int(d["auth_date"]) <= MAX_AGE and json.loads(d["user"])["id"] in ALLOWED_USER_IDS
```
`MAX_AGE` is 1 h for pairing and 12 h for a paired device (the app does not renew `initData` while it stays open).
The PC needs no secret for this, only the public key above and the bot's numeric id. HMAC (`secret = HMAC(key=b"WebAppData",
msg=token)`, then `hex(HMAC(secret, string))` where the string keeps `signature`) is the other way, and whoever reads girni's `.env` can forge it.

### Keys and pairing
- **No key in the button's address.** The button's URL goes to Telegram's server (`messages.requestWebView`, tdesktop source) and to every
  client logged in to the account, so a stolen session has it. The relay never receives a fragment, and that is all it protects against.
  Telegram adds `tgWebAppData`, version, platform and theme to the fragment; `telegram-web-app.js` reads `location.hash` and keeps them in
  `sessionStorage`. How the server merges them with a fragment of our own was not testable without a live button.
- **Pairing.** `sudo vpc pair` on the PC (girni: `ssh -t docketrun@192.168.29.133 sudo vpc pair`) makes S = 16 random bytes, valid
  5 minutes, 3 tries, once. It prints 26 base32 characters and a QR picture. Phone apps scan it (`showScanQrPopup`); Desktop and Web paste it.
- The page makes the device key: `subtle.generateKey({name:"ECDSA",namedCurve:"P-256"}, false, ["sign","verify"])`, keeps the CryptoKey in
  IndexedDB and calls `navigator.storage.persist()`.
- `lp(a,b,…)` means each part with a 2-byte length in front. Phone sends `{pub, label, initData, mac=HMAC(S, lp("vpc1 pair c", pc, pub))}`.
  The PC answers `{pc_pub, root_pub, mac=HMAC(S, lp("vpc1 pair s", pc, pc_pub, root_pub, pub))}` and the phone pins both keys.
  (`root_pub` is new compared with the trial.) The relay sees public keys only and cannot guess 128 bits.
- Each PC is paired by itself and each client (phone, desktop, browser) is its own device. A computer that is not his gets "keep until
  tonight". Further devices can be added from a paired one at level `danger`. A pairing makes a chat notice.

### The channel
```
hello   phone->PC  {v:1, dev, eph: ECDH P-256 raw 65 bytes, n: 32 random bytes}          dev = sha256(device pub)[:16]
hello2  PC->phone  {eph, n, sig}     T = lp("vpc1 server", pc, dev, eph_c, n_c, eph_s, n_s),  sig = ECDSA-SHA256(PC key, T)
both    ikm = ECDH;  th = SHA256(T || sig);  key_c2s, key_s2c = HKDF-SHA256(ikm, salt=th, info="vpc1 c2s" / "vpc1 s2c"), AES-256-GCM
rec 0   phone->PC  {sig: ECDSA(device key, lp("vpc1 client", th)), initData}
record  nonce = 4 zero bytes || 8-byte counter, AAD "vpc1"; the counter is never sent; a record that does not open ends the connection
```
Browser: `generateKey` ECDH, `exportKey("raw")`, `deriveBits(…,256)`, `importKey(…,"HKDF")`, `deriveKey`, `verify`, `sign`, `encrypt`, `decrypt`.
PC: `ec.generate_private_key(ec.SECP256R1())`, `EllipticCurvePublicKey.from_encoded_point`, `exchange(ec.ECDH(), …)`,
`HKDF(hashes.SHA256(), 32, th, info).derive`, `AESGCM`, `encode_dss_signature` / `decode_dss_signature`, nonces from `os.urandom(32)`.
**The same code runs twice.** A second channel inside the first goes from the phone to `rootd` (label `"vpc1 root"`, `rootd`'s key). Its
record 0 is `{sig, initData, pin | token, outer: th of the first channel}`. `rootd` then tells `pcd` that this session is unlocked.
The PIN, root actions and the root terminal travel only in the inner channel, so `pcd` cannot read or invent them.

### Levels
| Level | Needs | Actions |
|---|---|---|
| `look` | paired device and fresh `initData` | processor, memory, disk, heat, graphics, network counters, speed test, battery, state of Wi-Fi, Bluetooth, sound and screens, process names, session names, audit log, `/lock` |
| `use` | unlock | screen picture, mouse, keyboard, user terminal, files, clipboard, full command lines, end own processes, volume, media, lock the screen, Claude session output, start and stop |
| `root` | the same unlock, through `rootd` | root terminal, services, packages, system logs, Wi-Fi and Bluetooth on and off, IP, DNS, firewall (go back after 60 s unless confirmed over a new connection), suspend, restart, power off (confirm, 10 s to cancel) |
| `danger` | PIN or fingerprint again for this one action, and the PC's name typed | pair or revoke a device, change PIN or TOTP, Claude or GitHub login, partition or format, users and passwords, update or remove vpc, Face Guard unlock and learning |

On these PCs as they are, a user terminal or a mouse and keyboard is already root. So `use` needs the same PIN as `root`.
Every action stands in one table with its level; an unknown action is refused.

### PIN, fingerprint, how long
- **PIN:** at least 6 characters (8 advised), no obvious ones, **a different one on each PC** (girni's can be captured there). First set and
  reset with `sudo vpc pin` on the PC (typed twice). Changed in the app with the old one. Never typed into the chat.
- **Stored** in `/var/lib/vpc/pin.json`, root 0600: `hashlib.scrypt(pin, salt=os.urandom(16), n=2**17, r=8, p=1, maxmem=256*1024*1024,
  dklen=32)`, compared with `hmac.compare_digest`.
- **Attempts:** the counter is written and fsynced before the check, and checks run one at a time. 5 wrong from a device: 15 minutes pause.
  10: that device is revoked. 20 on a PC in 24 h: PIN and fingerprint off until `sudo vpc pin`. A right PIN resets. Each wrong one is a notice.
- **Fingerprint** (Android, iOS): after a PIN unlock, `BiometricManager.init` → `requestAccess` → `rootd` makes 32 random bytes →
  `updateBiometricToken(token)`; `rootd` keeps their SHA-256 per device for 30 days. Later `authenticate` returns the token, it goes in
  record 0 instead of the PIN, and `rootd` answers with a new one to store at once (Android needs no second touch within 60 s). The old one
  stays valid until the new one is used. Tokens die on PIN change, revoke and `/lock`.
  Android destroys the key when a fingerprint is added (`BotBiometry.java:321-326`), so a thief who knows the screen PIN gains nothing.
- **Desktop and Web** have no fingerprint: type the PIN on an on-screen keypad (so the browser does not save it). Idle limit 15 minutes.
- **How long:** one unlock opens `use` and `root` for at most 4 h, 30 minutes without input, and ends when the app is closed, hidden for
  5 minutes, or locked. Nothing of it is stored on the device. A running root command is not killed; its input waits for the next unlock.

### Audit log and notices
- `rootd` appends one JSON line per event to `/var/log/vpc/audit-YYYY-MM.log` (root:adm 0640, `chattr +a`): `{seq, time, device, event,
  detail, prev}`, `prev` = SHA-256 of the line before. The same line goes to the journal (persistent on both). No PIN, token or keystroke.
- `rootd` sends the notices itself with a root-only copy of the bot key (`/etc/vpc/bot.env`), so `pcd` cannot hold them back: pairing,
  revoke, unlock, wrong PIN, lock-out, root terminal, every root and danger action with its result, auto-revert, service start, changed code.
  Each carries `seq`, 8 characters of the hash and a **Close everything** button.
- mercy copies girni's log over ssh every 10 minutes. `sudo vpc log --verify` checks the chain. Root can still rewrite a log; the chat and
  mercy's copy then disagree.

### Closing everything
- `/lock` (chat command, button on each notice): both PCs end all app connections, stop screen and input, release held keys, kill the app's
  terminals, drop unlocks and fingerprint tokens. No PIN, because it only takes access away.
- `/panic`: `/lock`, stop every Claude Code session (a second remote shell), disconnect from the relay, stay off until `sudo vpc on` at the PC.
- On the PC without network: `vpc lock`, `vpc panic`. The chat path does not use the relay.
- Lost phone: end its session in Telegram (Settings, Devices), send `/lock`, revoke the device (a `/devices` button in the chat, or on the
  PC). Ending the Telegram session alone does not stop an open app or remove its key.

### What must be true
- **Relay:** `wss` only; no bot key; stores nothing; a PC registers by signing the relay's challenge; a phone is joined to a PC only after the
  relay has checked `Origin` and the owner's `initData` (public key only); 1 MiB per message; rate limits; nothing secret in a URL.
- **Page:** `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:;
  connect-src 'self' wss://pc.docketrun.in; manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none';
  frame-ancestors https://web.telegram.org https://*.telegram.org`; no `X-Frame-Options`; `telegram-web-app.js` and xterm.js served from the
  page; names of files, processes, networks, devices and windows only through `textContent`. The button is the menu button for the owner's
  chat or an inline button.
- **PCs:** no listening TCP port; `pcd`→`rootd` over `/run/vpc/rootd.sock` with `SO_PEERCRED`; `rootd` installed root-owned in `/opt/vpc`, run
  as `/usr/bin/python3 -I -B`; commands are argument lists, never shell text; networks and devices named by UUID or address, `--` before names.
- **Terminal:** started with an argument list and a `cwd` (never `cd <path> && …`), environment built from nothing; OSC 52 clipboard writing
  off; a link opens only after its address is shown; keystrokes not logged; the root terminal is a root tmux, reattached after an unlock.
- **Files:** as the user; basename only (refuse empty, `.`, `..`, `/`, NUL); destination resolved with `realpath`; new file with
  `O_EXCL|O_NOFOLLOW`, then rename; overwrite on a second tap; size and free-space limit; never run or unpack an upload.
- **Chat:** private chats only; status and `/lock` free; restart or network from chat needs a TOTP code (`/reboot girni 123456`, each code
  once, 5 tries per 15 min); a button that changes something expires after 60 s, because a PC that takes over answers queued taps
  (`lead.py:71`). Never the PIN.

## Faults found (today)
| # | Severity | Place | Who gets what | Fix |
|---|---|---|---|---|
| 1 | High, confirmed by trial | `bot.py:169`, `account_ui.py:26,50,68`, `agent.py:86-98` | Whoever holds the owner's Telegram logs a PC's Claude into his own account, opens a project, and has a `bypassPermissions` session: a shell on both PCs (the real `claude` login was not run) | Take the switch out of the chat; do it in the app at `danger` |
| 2 | High, confirmed | `github.py:51` (`--insecure-storage`), girni | Anyone or anything on girni's login can rewrite or delete all the owner's repositories, also the one Coolify would build the page from, which then takes mercy | Own GitHub account or fine-grained token for girni, no `delete_repo`; deploy the page from mercy, not by push |
| 3 | High, confirmed | both PCs, not the bot's code | Any process of the user is root (askpass helper; `docker` group) | Owner's choice (open point 1); while either stays, the PIN guards only against phone and Telegram thieves |
| 4 | Medium, by trace | `guard_ui.py:56,73` | A stolen session unlocks Face Guard or teaches it a thief's face (`fg:unlock`, `fg:ok:<id>`) | Approve in the app or with TOTP |
| 5 | Medium, by trace | `github_ui.py:33` | The same session switches the PC's GitHub login to its own account | Move into the app |
| 6 | Medium once the app calls it | `agent.py:46,86-98,159` | `open_chat` trusts any folder (its hooks run) and puts `chat` into the command unchecked; today the chat passes only stored values | UUID check for `chat`; `path` must be a listed project or home |
| 7 | Low | `ui.py:29`, `bot.py:239-243` | Added to a group, the bot posts project names and terminal output there | `filters.ChatType.PRIVATE`, also for buttons |

Held: three hostile e-mail addresses did not break `account.start`'s quoting. No token-shaped string in git history or files.
`semgrep scan --metrics=off --config p/owasp-top-ten --config p/secrets`: 187 rules, 19 files, 1 hit (`sessions.py:154`, SHA-1 only makes a
tmux name unique: noise). The semgrep MCP tool on 17 files: the same hit. Not looked at: face-guard daemon, other services on the PCs.

## What works where
| | mercy | girni |
|---|---|---|
| Ed25519 check with apt `python3-cryptography` | yes, 46.0.5 | yes, 3.4.8 |
| Channel trial (PC side) | yes | yes |
| scrypt 2^17 | 256 ms | 373 ms |
| `cryptography`, `websockets` in the bot venv | missing | missing |
| User is root without typing (askpass, docker) | yes | yes |
| GitHub token | keyring | plain file |
| SSH with a password | not checked | accepted |
| Other remote control running | AnyDesk; Deskflow on 0.0.0.0:24800 | AnyDesk, RustDesk, KDE Connect; `playit` tunnel service |

| Telegram client | Pairing code | Fingerprint | Note |
|---|---|---|---|
| Android | scan or paste | yes (source) | web storage is enabled (source); that the key outlives a restart is not tested |
| iOS | scan or paste | expected, not verified | source not read |
| Desktop | paste (no scanner) | no (source) | `SecureStorage` unsupported |
| Web A, Web K | paste (no scanner) | no (source) | page runs in a frame with `allow-same-origin`, without `allow-downloads` |

## Traps
1. HMAC `initData` can be forged with the bot key, which girni holds. Verify `signature`; leave `hash` and `signature` out of the string.
2. A button on the reply keyboard opens the app with empty `initData`. Use the menu button or an inline button.
3. WebCrypto signs ECDSA as 64 raw bytes; `cryptography` wants DER.
4. `hashlib.scrypt` with n=2^17 fails without `maxmem`; parallel checks each take 128 MiB.
5. A counter that restarts under an old key breaks AES-GCM. New keys for each connection.
6. Wi-Fi and Bluetooth names are chosen by strangers. One `innerHTML` hands over both PCs.
7. A held key or mouse button outlives a dropped connection unless the PC releases it.
8. `requestAccess` and `authenticate` throw where biometrics are unavailable: test `isBiometricAvailable` after `init`.
9. Sandboxing `pcd` does not separate it from the same user's tmux, ssh or desktop. Sandboxing `rootd` also cages its root terminal.
10. `logrotate` cannot rename a `chattr +a` file.
11. Telegram Web blocks downloads from the frame. `downloadFile()` needs a public https address, which would show the file to the relay.
12. Running `rootd` from the repo or the bot venv gives root to whoever can edit them; `deploy.sh` must not overwrite `/opt/vpc`.

## What is impossible
- Protecting girni from a person with its login while that login can become root.
- Protecting a web page from the server that delivers it.
- A terminal or mouse and keyboard "without root" on these PCs as they are.
- A fingerprint on Telegram Desktop or Web. A secret chat fallback: bot chats are not end-to-end encrypted.
- Guarding the shells that the Claude app on an unlocked phone already has.

## To install (nothing was installed)
- Both PCs, bot venv: `cryptography`, `websockets` (pip, pinned). `rootd` uses the apt `python3-cryptography` that is already there.
- Both PCs: `qrencode` (apt, 4.1.1 offered) for the QR picture; without it the text code works.
- Both PCs: two systemd units and `/opt/vpc` (needs sudo). Page: copies of `telegram-web-app.js` and xterm.js. Phone: an authenticator app if TOTP is chosen.

## What the other parts must know
- **Relay and page:** the two "must be true" lists; the relay needs the PCs' public keys and the bot id, never the bot key. If the page is
  also an installable PWA (the owner's rule for new apps), outside Telegram it has no `initData` and only says to open it from the bot.
- **Screen and input:** `use`; watching sends no input; release all keys when the channel ends; a WebRTC DTLS fingerprint travels inside the
  channel. On Desktop and Web forward no key while a PIN or confirm dialog is open, and drop (never queue) keys typed after the unlock ended.
- **Terminal, files:** the rules above; root terminal only through `rootd`.
- **Settings and network:** root changes are fixed `rootd` actions; the 60 s revert timer runs on the PC.
- **Bot:** menu button, `/lock`, `/panic`, TOTP fallback, faults 1, 4, 5, 7.
- **Deploy:** build on mercy, no auto-deploy from GitHub.

## Open points for the owner
1. Delete the askpass helper and leave the `docker` group on both PCs, or accept fault 3. Deleting it also ends Claude sessions running
   `sudo` by themselves, which your global instructions rely on today; keeping it means the PIN is no barrier to code on the PC.
2. girni: separate logins for colleagues, SSH keys only, check what `playit` exposes, and tell colleagues that their screen can be watched.
3. A GitHub login of its own for girni.
4. A page host apart from the Docketrun server, or accept that whoever takes that server takes the PCs at the next opening.
5. Unlock at every opening (advised; one touch on the phone), or kept 4 h on a device as "once every few hours" may mean.
6. Account switch, GitHub login and Face Guard unlock leave the chat.
7. Restart and network from the chat with TOTP, or not at all.
8. AnyDesk, RustDesk, Deskflow, KDE Connect: keep or switch off. This design does not make them safer.
