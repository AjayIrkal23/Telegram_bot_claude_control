# Contracts of Docketrun Assist (inside: the virtual PC, `vpc`)

Everything that two parts share. A worker builds against this file. Nobody changes a name here without changing every user of it.
Part of [SPEC.md](SPEC.md).

## 1. Conventions

- JSON text, UTF-8. `b64u` is base64url without padding.
- `lp(a, b, …)`: each part preceded by its length as 2 bytes big-endian, then concatenated. Text is encoded UTF-8.
- Times are Unix seconds. Sizes are bytes unless said.
- The PCs stand in one list, `vpc/pcs.json` (section 2), today mercy with `pc.docketrun.in` and girni with `pc-girni.docketrun.in`. Code never
  decides by a name: where these files say "mercy only" or "on girni", it asks for the reason, which is a capability (`caps`), the kind of session
  (Wayland, X11), its `system` (section 24) or `shared` (other people use this PC). Names stand only in that list, in the registry (10) and in texts. In every
  cryptographic input, `host` is the host of the PC that is being talked to.
- All Python in `vpc/` runs on 3.10 (girni) up to 3.14 (mercy's system Python): no `asyncio.TaskGroup`, `asyncio.timeout`, `except*`,
  `typing.Self` or `tomllib`.
- **The app is called "Docketrun Assist"** (his word of 23 December, 08:15), "Assist" where there is room for about twelve letters: under the icon and on the menu
  button of the chat. Every text that he sees says this name and never "virtual PC". Inside, the names stay: `vpc`, `vpc-root`, `vpc-agent`, `vpc.off`, the command
  `vpc`, `/opt/vpc`, the extension `virtual-pc@docketrun`, the addresses; so does the name of the bot in Telegram. In the page `APP_NAME` and `APP_SHORT` of the core hold
  it, in Python `protocol.APP_NAME`.
- Commands are argument lists, never shell strings. `--` stands before every name that came from outside.

## 2. Folders and files

Repository (source):

```
front/                Go module vpcfront: the program on the server, Dockerfile, check-image.sh, tests
vpc/__init__.py
vpc/pcs.json          the PCs; the installer writes every settings file from it
vpc/common/           protocol.py, registry.py, protect.py, ptybridge.py, term.tmux.conf, files/, actions/<area>.py
vpc/root/             vpc-root: main.py, server.py, auth/, areas/<area>.py, cli.py (the `vpc` command)
vpc/agent/            vpc-agent: main.py, server.py, session.py, dispatch.py, ..., areas/<area>.py, helpers/ (gi scripts)
vpc/screen/           vpc-screen: main.py, mutter.py, x11.py, ...
vpc/door/             Go module vpcdoor: TLS, certificate, static files, link to the front
vpc/extension/virtual-pc@docketrun/   GNOME extension for mercy (metadata.json, extension.js)
vpc/web/              Vite app: src/core/, src/areas/<area>/, public/
agent.py, account.py, github.py, history.py, sessions.py, projects.py, face_guard.py, chatfiles.py   the bot's own modules, which the app uses too (21, 22.4)
vpc/changes.json      what is new in each version, newest first; the installer takes the build number from it (section 20.3)
vpc/systemd/          vpc-root.service, vpc-agent.service (user unit)
vpc/tests/            pytest; vpc/tests/e2e/ the end-to-end run, vpc/tests/real/ the run on a real PC
vpc/pytest.ini        `pythonpath = ..`: makes vpc/ the root folder of its tests, so that the bot's conftest.py is not loaded for them
vpc/requirements.txt  agent venv
vpc/install.sh, vpc/uninstall.sh
```

`vpc/pcs.json`:

```json
[{"name": "mercy", "host": "pc.docketrun.in", "system": "linux", "shared": false, "letter": "M", "shape": "circle", "place": "home desktop"},
 {"name": "girni", "host": "pc-girni.docketrun.in", "system": "linux", "shared": true, "letter": "G", "shape": "square", "place": "office server, shared",
  "wake": "04:42:1a:1b:a6:0c"}]
```

The page of the first PC serves all of them. A PC accepts that page and its own (`origins`), so mercy accepts no page but its own. `system` is `linux`, later also `windows`;
an entry without it is `linux` (section 24). `wake` (optional) is the hardware address of the network port through which this PC can be switched on. The installer writes it into `agent.json` of the other PCs only, never
into `config.json`, which everybody can read.

Installed on a PC:

| Path | Owner, mode | Holds |
|---|---|---|
| `/opt/vpc/vpc/` (the Python package), `/opt/vpc/web/`, `/opt/vpc/door/vpc-door`, `/opt/vpc/{agent,account,github,history,sessions,projects,face_guard,chatfiles}.py` (copies of the bot's own modules, sections 21 and 22) | root, 0755/0644 | code and page |
| `/usr/local/bin/vpc` | root | calls `/usr/bin/python3 -I /opt/vpc/vpc/root/cli.py` |
| `/etc/vpc/root.json`, `/etc/vpc/bot.env` | root 0600 | config of vpc-root; `TELEGRAM_BOT_TOKEN` copied from the bot's `.env` |
| `/var/lib/vpc/{pin.json,devices.json,root_key.pem,push_key.pem,state.json,pending-*.json,packages.txt}` | root 0600 | PIN hash, devices with their push subscriptions, root key, the key that signs notifications (section 19.2), counters, changes in flight, the apt packages that the installer added |
| `/opt/vpc.before` | root | the version before this one, for the way back (install.md 1) |
| `/var/log/vpc/audit-YYYY-MM.log` | root:adm 0640, `chattr +a` | audit log |
| `/run/vpc/root.sock`, `/run/vpc/term.sock` | root:`<user group>` 0660, root 0600 | vpc-root's socket; tmux socket of the root terminals. The folder stays when vpc-root restarts |
| `~/.config/vpc/agent.json` | user 0600 | config of agent and door, with the front key |
| `known.json` in the agent's `state_dir` | user 0600 | addresses (IPv6 as /64) from which a paired device has logged in: device id and time, at most 200, 30 days; gone with `off` or the device (section 7) |
| `~/.config/vpc-front/` (mercy only) | user 0700 | link certificate, the front keys of all PCs, `server.env`, `labels.txt` (install.md 1) |
| `~/.local/state/vpc/` | user 0700 | `certs/` (door), `prefs.json`, `terms.json`, `speed.json`, `usage.json` (traffic by hour, day and month), `agent-state.json`, `watch.json` (what was told already, section 19.6), `transfers.json` (what went through, 22.1), `chat-folders.json` (where the chat may put files, 22.4) |
| `$XDG_RUNTIME_DIR/vpc/{agent.sock,ctl.sock}` | user 0600 | door→agent, bot→agent |
| `~/.local/share/vpc/venv` | user | the agent's venv |

Installed code imports with `sys.path.insert(0, "/opt/vpc")`; `vpc-root` runs `/usr/bin/python3 -I -B`, so it must add the path itself.
From a source tree (tests) the same imports work from the repository root.

`~/.config/vpc/agent.json` (mercy shown):

```json
{"pc": "mercy", "host": "pc.docketrun.in", "shared": false,
 "front": {"addr": "pc.docketrun.in:443", "cert_sha256": "<64 hex>", "key": "<64 hex>"},
 "origins": ["https://pc.docketrun.in"],
 "acme": {"email": "", "directory": "https://acme-v02.api.letsencrypt.org/directory"},
 "web_root": "/opt/vpc/web", "root_socket": "/run/vpc/root.sock", "projects_roots": ["/home/mercy/CODE_FILES"],
 "wake": {"girni": "04:42:1a:1b:a6:0c"},
 "bot": {"env": "/home/mercy/CODE_FILES/Telegram_bot_claude_control/.env", "claude_cmd": "claude remote-control --spawn same-dir …", "github_scopes": "workflow"}}
```

`bot`: what the programs of sections 21 and 22 need from the settings of the bot on this PC: where its `.env` lies (its token is read from there at the moment it is needed and
stands in no other file of the user), and its `CLAUDE_CMD` and `GITHUB_SCOPES`. Without a bot on the PC the key is missing, and `caps.claude` and the files in the chat too.

girni: `"host": "pc-girni.docketrun.in"`, `"shared": true`, `front.addr` `pc-girni.docketrun.in:443`,
`"origins": ["https://pc.docketrun.in", "https://pc-girni.docketrun.in"]`, `"wake": {}`.

`/etc/vpc/root.json`:

```json
{"pc": "mercy", "host": "pc.docketrun.in", "shared": false, "user": "mercy", "uid": 1000,
 "owner_ids": [123], "bot_ids": [456], "origins": ["https://pc.docketrun.in"],
 "switches": {"unlock_hours": 4, "idle_minutes": 15, "danger_minutes": 0, "pin_days_computer": 1, "pin_days_phone": 30, "bio_days": 30,
              "web_unused_days": 90, "web_max_days": 365, "max_browsers": 10,
              "login_unused_days": 30, "login_max_days": 180, "web_control": "phone",
              "screen_view_first": false, "screen_notice": false, "updates": "allow"}}
```

girni: `shared`, `screen_view_first` and `screen_notice` `true`, `origins` as in its `agent.json` (mercy's page first). `danger_minutes`: how long one
PIN, fingerprint or passkey also covers `D` actions (section 6.2; 0 = each asks for itself). `updates` is `allow` or `list_only` (then every `pkg.*`
change and switching automatic updates on are refused). `bot_ids` is a list so that a second bot can be added later without code.

Front (server) environment: `PC_KEYS="pc.docketrun.in=<sha256 hex of mercy's front key>,pc-girni.docketrun.in=<sha256 hex of girni's>"` (one entry
per PC of the list), `LINK_CERT`, `LINK_KEY` (each the base64 of a PEM file, so that no environment value has several lines), `LISTEN` (`:8443`),
`HEALTH_LISTEN` (`:8080`).

**Test mode** (for tests and the end-to-end run, only when the process does **not** run as root; ignored otherwise): `VPC_TEST=1`, the config
paths from `VPC_ROOT_CONFIG` / `VPC_AGENT_CONFIG`. On vpc-root's socket the own uid then also counts as uid 0 (section 8). The configs may hold:

| Key | Of | Meaning |
|---|---|---|
| `state_dir`, `root_socket` | both | folders and sockets of their own |
| `clock` | both | a file with a number of seconds that is added to their time; every wait looks at it once a second, so that a test lets 60 s pass at once |
| `tg_public_key`, `bot_api` | vpc-root | hex key in place of Telegram's; base URL of a fake Bot API |
| `push_api` | vpc-root | base URL of a fake push service (`http://127.0.0.1:<port>`): subscriptions below it are accepted too (section 19.4) |
| `exec: "record"` | vpc-root | a command is written to `exec.log` and answered from `<fixtures>/exec.json` (`[{argv, rc, out}]`, the first entry whose `argv` is its beginning; else 0 and nothing). The 60 s timer of section 11 then runs inside vpc-root. Root files, their jobs and root terminals do work, as the own user, with the tmux socket in `state_dir` and without a systemd scope |
| `fixtures` | both | the folder of these files. The agent serves a topic from `topics/<topic>.json` when that file exists, takes its `caps` from `caps.json`, and answers a `by: A` action from `acts/<id>.json`, writing it with its arguments to `acts.log` instead of running it |
| `env` | agent | added to what `ctx.env()` returns; `GSETTINGS_BACKEND=keyfile` with a private `XDG_CONFIG_HOME` lets settings rows really write without touching the desktop |
| `screen_cmd`, `door_bin`, `door_args` | agent | the screen child; the door child and extra arguments (the door takes `--test-cert`, `--test-key`, `--front-addr`) |

## 3. Front ↔ PC (the link)

The server's Traefik passes TCP through by name to the front on `:8443`. For each accepted connection the front:

1. reads an optional PROXY protocol v1 line (`PROXY TCP4|TCP6 src dst sport dport\r\n`); without one the source address is the peer's;
2. reads the TLS ClientHello without answering it (read into a buffer) and takes server name and ALPN;
3. if ALPN offers `vpc-link/1`: it is a PC. The front finishes TLS itself with `LINK_CERT`;
4. otherwise it is a visitor: if the server name is one of `PC_KEYS`, it takes an idle link of that name (waits up to 10 s for one), writes the
   open line, then the buffered bytes, and copies both ways until either side closes. No link or unknown name: close.

Inside a link (lines of JSON, `\n`):

- PC → front, first line within 5 s: `{"v":1,"host":"pc.docketrun.in","key":"<64 hex>"}`. The front compares `sha256(key)` with `PC_KEYS[host]` in
  constant time and answers `{"ok":true}` or closes.
- While idle the front sends `{"t":"ping"}` every 25 s; the PC answers `{"t":"pong"}`; either side closes after 60 s of silence.
- When a visitor arrives: front → PC `{"t":"open","addr":"203.0.113.9:51234"}`. After that line the stream carries only visitor bytes (both
  directions). The PC reads its line with a buffered reader and passes the buffered rest on.
- One link serves one visitor. The PC keeps **6 idle links** and dials a new one as soon as one is opened; reconnect delays 1 s doubling to
  30 s with jitter. The front keeps at most 16 idle links per name and closes the oldest.
- PC side TLS: server name = own host, ALPN `vpc-link/1`, no CA check, but `sha256(server certificate DER) == front.cert_sha256` or abort.

Front limits: 64 open visitor connections and 60 new ones per minute per source address; 200 open per name; 8 KiB of ClientHello; the whole
ClientHello within 10 s. The front logs only counters every 10 minutes (visitors, refused, links per name); never addresses or content.
`GET /healthz` on `HEALTH_LISTEN` (inside the container only) answers `ok`.

## 4. The door (HTTP on the PC)

`vpc-door --config ~/.config/vpc/agent.json` (a child of vpc-agent). Over its standard input the agent tells it `{"known": [address or /64, …]}`, whole each time, at the start of the door and at each change (section 7). It keeps the links of section 3 and serves every visitor stream as HTTPS
(HTTP/1.1 and h2) with a certificate from Let's Encrypt obtained by TLS-ALPN-01 (`golang.org/x/crypto/acme/autocert`, cache
`~/.local/state/vpc/certs`, host whitelist = own host). Flags for tests only: `--test-cert C --test-key K` (no ACME), `--front-addr A`.
`vpc-door --account` prints the ACME account URL (for the DNS CAA entry). `SIGHUP`: close every link and visitor connection, forget DNS
answers, dial again. Exit when stdin closes (the agent holds the pipe). It writes `{"links": <idle links>}` as a line to stdout whenever the number
changes, which the agent shows in `status` (section 9): 0 means that nobody can reach this PC from outside. When the door ends by itself, the
agent starts it again after 1 s, doubling to 30 s.

| Path | Serves | Rules |
|---|---|---|
| `GET /healthz` | `ok` | |
| `GET /` | `web/index.html` (browser door) | CSP with `frame-ancestors 'none'`, COOP `same-origin` |
| `GET /tg/` | `web/tg/index.html` (Telegram door) | CSP with `frame-ancestors https://web.telegram.org https://webk.telegram.org https://weba.telegram.org` |
| `GET /assets/…`, `/fonts/…`, `/icons/…`, `/vendor/telegram-web-app.js` | static | hashed assets `Cache-Control: immutable`, others `no-cache`; where `<file>.br` or `<file>.gz` lies beside a text file and the browser takes it, that one is sent (`Vary: Accept-Encoding`); the build makes them (install.md 1) |
| `GET /config.json`, `/sw.js`, `/manifest.webmanifest`, `/offline.html` | static | `config.json` `no-store`, `sw.js` `no-cache` |
| `GET /ws/rpc`, `/ws/term`, `/ws/screen` | proxied to the agent's `agent.sock` | `Origin` must be in `origins`, else 403; no compression |
| `GET /dl/<token>` | proxied | `Access-Control-Allow-Origin` echoes the `Origin` when it is one of `origins` or `https://web.telegram.org`, with `Vary: Origin`; else none |
| `PUT /up/<token>`, `OPTIONS /up/<token>` | proxied; preflight answered | allowed origins as above; CORS headers echo the origin |
| anything else | 404 | |

Every response: `Strict-Transport-Security: max-age=31536000`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`; no
`X-Frame-Options`. CSP (both pages, `frame-ancestors` as above; the hosts in `connect-src` are those of `pcs` in `config.json`):

```
default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:;
font-src 'self'; connect-src 'self' https://pc.docketrun.in https://pc-girni.docketrun.in wss://pc.docketrun.in wss://pc-girni.docketrun.in;
worker-src 'self' blob:; manifest-src 'self'; base-uri 'none'; form-action 'none'
```

The door removes every incoming `X-Vpc-*` header, sets `X-Vpc-Addr` to the address of the `open` line and leaves `Origin` as it is, because
the agent hands it to vpc-root (section 8). Server limits: header read 10 s, headers 16 KiB, idle 60 s, at most 64 visitor streams at once.
WebSockets run over HTTP/1.1: the h2 server must not advertise extended CONNECT (RFC 8441); a test opens a WebSocket while pages are served
over h2.

`/opt/vpc/web/config.json` (written at install):

```json
{"pc": "mercy", "build": "2026-12-24.1", "bot": "<bot username>", "caa": false, "pcs": [ …the entries of vpc/pcs.json without `wake`… ],
 "changes": [{"build": "2026-12-24.1", "what": ["Notifications on your phone, also when the app is closed."]}]}
```

`changes`: the ten newest entries of `vpc/changes.json`, for the dialog about a new version (section 20.3). Everybody on the internet can read this file,
so nothing private stands in it and no weakness that the other PC still has.

`caa`: the DNS has a CAA entry for this host that names this PC's ACME account. The installer looks it up; until it is `true` the app says that
the server could get a certificate of its own (ui-shell.md 7).

## 5. Browser ↔ PC: the rpc socket `wss://<host>/ws/rpc`

Text frames, one JSON object each. Before `ready`: at most 8 KiB per message, 10 s until the first `auth`, `pair` or `web_begin` (a browser
whose number is still to be typed keeps its socket until `expires`), at most 256 unauthenticated sockets (section 7) on the PC and 8 per address. After
`ready`: 4 MiB from the browser, 8 MiB from the PC. The agent pings every browser socket (this one, `/ws/term`, `/ws/screen`) every 20 s and closes it
when no pong comes within 10 s (aiohttp: `heartbeat=20`), so a phone that vanished counts as gone after half a minute.

### 5.1 Handshake

Device key: ECDSA P-256, made with `crypto.subtle.generateKey(…, false, ["sign","verify"])`, kept as `CryptoKey` in IndexedDB database `vpc`,
store `keys`; one per page origin, paired with each PC separately. `device` = first 16 hex characters of `sha256(raw public key, 65 bytes)`.
WebCrypto signatures are raw `r||s` (64 bytes); Python converts with `encode_dss_signature`.

```
PC  → {"t":"hello","v":1,"pc":"mercy","host":"pc.docketrun.in","nonce":"<b64u 32 bytes>","login":true,"root_pub":"<b64u 65>"}
      login: a name and a password are set here (section 25)
app → {"t":"auth","device":"…","sig":"<b64u>","platform":"android|ios|tdesktop|weba|webk|browser","init_data":"…"?}
      sig = ECDSA-SHA256(device key, lp("vpc1 auth", host, nonce bytes))
      init_data is sent by /tg/ only, exactly as Telegram gave it
PC  → {"t":"ready","sid":"<b64u 16>","device":{"id":"…","label":"…","door":"tg|web","phone":true},
       "unlocked_until":null,"methods":["pin","bio","passkey"],"pin_set":true,"root_pub":"<b64u 65>",
       "pc":{"name":"mercy","host":"…","os":"Ubuntu 26.04","system":"linux","shared":false,"caa":false},"pages":[…],"caps":{…},"switches":{…},
       "registry":[…with this PC's levels (`level_shared` applied) and texts…],"prefs":{…},"build":"…"}
   or {"t":"refused","code":"unknown_device|revoked|bad_signature|bad_init_data|not_owner|door_closed|locked_out","msg":"…"} + close 4001
```

`v` in `hello` is the number of this protocol (today 1). It goes up only when an app that knows the former number cannot work with the PC any more; section
20.4 says what the app does then. Everything else is an addition: a side ignores fields, messages and `caps` that it does not know.

`platform`: a phone or tablet sends `android` or `ios`, in the browser door too (an iPad that calls itself a Mac shows itself by its touch points); a
computer sends `tdesktop`, `weba`, `webk` or `browser`. **A device is a phone** (`phone`; the rules of section 7) exactly when it was paired with
`android` or `ios`, which is `platform` in `pair` and `os` in `web_reveal`. vpc-root keeps that; a later `auth` does not change it.

`methods`: how this device may unlock now. `pc.caa`: `caa` of this PC's own `config.json` (section 4), because the page of one PC serves all and each
has an entry of its own. `caps`: booleans and facts the app shows things by: `wifi, bluetooth, sound_out, camera, mutter, x11, face_guard, extension,
warp, rtc, docker, pm2, claude, desktop` (false when nobody is logged in), `own` (the PC is not shared), `wake` (the names of the PCs that this one can switch
on, or false). Each area names its own (section 18).

### 5.2 Pairing with a code (first device, or when the PC is at hand)

The code is 16 random bytes `S` shown as 26 base32 characters (A-Z2-7, groups of 4), valid 5 minutes, 3 wrong tries for each address (and three apart for Telegram, so that a stranger cannot use up the code), once. It comes from
`sudo vpc pair` (terminal or `--screen`, which shows it in a window on the PC) or from the action `vpc.pair.code` on a paired device.

```
app → {"t":"pair","pub":"<b64u 65>","label":"Ajay's phone","platform":"android","init_data":"…"?,"mac":"<b64u>"}
      mac = HMAC-SHA256(S, lp("vpc1 pair", host, pub bytes))
PC  → {"t":"paired","device":"…","root_pub":"<b64u 65>","mac":"<b64u>"}       mac = HMAC-SHA256(S, lp("vpc1 pair ok", host, pub, root_pub))
app   checks mac, pins root_pub for this PC (IndexedDB), then sends `auth` on the same socket (same nonce)
```

Pairing through `/tg/` needs `init_data` not older than 1 hour. The label is at most 40 characters.

### 5.3 Connecting a browser by number (browser door, when no code is at hand)

```
app → {"t":"web_begin","pub":"<b64u 65>","commit":"<b64u>"}     commit = SHA256(lp("vpc1 web commit", host, pub, nB)), nB = 32 random bytes
PC  → {"t":"web_challenge","req":"<b64u 16>","root_pub":"<b64u>","nonce_p":"<b64u 32>"}
app → {"t":"web_reveal","req":"…","n_b":"<b64u>","browser":"chrome|edge|firefox|safari|other",
       "os":"windows|macos|linux|android|ios|other","own":true}
both  T = lp("vpc1 web pair", host, pub, nB, root_pub, nonce_p); number = int(SHA256(lp("vpc1 web number", T))[:8]) mod 10^8, shown "1234 5678"
PC  → {"t":"web_wait","req":"…","expires":1766500000}            and the bot asks the owner in Telegram (section 16)
app → {"t":"web_resume","req":"…","sig":"<b64u>"}                  after a reload: sig over lp("vpc1 web resume", host, nonce, req)
PC  → {"t":"web_result","req":"…","approved":true,"device":"…"}    then the app sends `auth` over the nonce of this socket's `hello`,
                                                                   which is still good (section 8); this session is already unlocked
```

The number is typed, never chosen from a list: a paired, unlocked phone runs `vpc.web.approve {number}` (danger, PIN). Limits kept by vpc-root
across restarts: 20 requests in 10 minutes, 100 a day, 10 waiting at once, each 5 minutes and once. `own: false` ("this computer is not mine"): the key
stays in memory only, no passkey, the entry dies with the session (4 h at most).

**When the door is closed.** By itself only the asking stops: for 1 hour after three approvals in a row whose number fits no request, and after "Not me"
or two unanswered questions until `vpc.web.door {open: true}` allows it for 10 minutes (a browser approved in that time ends the stop). While it is
stopped only `web_begin` is refused, with `door_closed`; browsers that are connected get in as always, so a stranger's requests never lock his own out.
When **he** closes the door (`vpc.web.door {open: false}`, `close_door`; `browser_door` is then false), every browser is out: their sessions end, and
`auth` and `web_begin` of a browser answer `door_closed` until `vpc.web.door {open: true}` comes from the app inside Telegram.

### 5.4 Messages after `ready`

| Direction | Message | Meaning |
|---|---|---|
| → PC | `{"t":"req","id":7,"act":"settings.list","args":{"panel":"mouse"}}` | run an action or query by the agent (section 10) |
| → PC | `{"t":"root","id":8,"body":"…","sig":"…"}` | signed action for vpc-root (section 6.2): every action whose `by` is `R` or whose level is `D` |
| → app | `{"t":"prefs","prefs":{…}}` | what he has set in the app, to every connection of the device at each unlock. Before the unlock `ready.prefs` holds only `haptics` and `files.awake`; a new key counts as "after the unlock" until it is put on that list with a reason. At the lock the page forgets the rest |
| → PC | `{"t":"unlock","id":9,"seal":{…}}` | unlock with PIN, fingerprint token or passkey (section 6.1) → `{unlocked_until, reply?, need?: "pin"}`; after a fingerprint `reply` holds the next token, which the app stores in place of the old one |
| → PC | `{"t":"passkey_options","id":11}` | → `{challenge, rp_id, user_id, user_name, exclude, allow}`, before `create()` or `get()`; `rp_id` is the host of the page, also when the PC is the other one |
| → PC | `{"t":"passkey_register","id":12,"cred_id","spki","alg","client_data","auth_data"}` | after `create()` |
| → PC | `{"t":"login_pass","id":14,"host":"pc-girni.docketrun.in"}` | → `{pass, root_pub, until}`: with it this browser may look at that PC (section 25.3) |
| → PC | `{"t":"bio_enroll","id":13,"seal":{…}}` (seal with `pin`) | → `{reply}`: the first fingerprint token (section 6.1) |
| → PC | `{"t":"sub","id":10,"topic":"live","args":{}}`, `{"t":"unsub","id":10}` | topics of section 10.4 |
| → PC | `{"t":"active"}` | he touched, typed or clicked; at most once in 30 s (keeps the unlock) |
| → app | `{"t":"res","id":7,"ok":true,"data":…}` or `{"t":"res","id":7,"ok":false,"code":"…","msg":"…","extra":{}}` | answer |
| → app | `{"t":"ev","id":10,"data":…}` | topic data; `id` is the sub's id |
| → app | `{"t":"change","change":{…}}` | a change with a way back (section 11) |
| → app | `{"t":"job","job":{…}}` | progress of a job (section 12) |
| → app | `{"t":"ask","ask":{…}}` | a question of the PC, e.g. Bluetooth pairing; the app core shows it and answers with `bt.answer` (section 10.3) |
| → app | `{"t":"locked","reason":"idle|expired|lock_all|revoked|off"}` | streams have ended; show the unlock sheet |
| → app | `{"t":"toast","kind":"info|warn","text":"…"}` | |

`req` for an action whose `by` is `R` or whose level is `D` is answered `need_signed`. An unknown `act` is `unknown_action`.

### 5.5 Error codes and close codes

`bad_args`, `unknown_action`, `need_signed`, `not_found`, `not_supported` (this PC lacks it; `msg` says why), `locked`, `need_pin`
(danger: send the seal), `wrong_pin` (`extra.tries_left`), `wrong_token` (unknown or old fingerprint token: show the keypad; it does not count
as a wrong PIN), `locked_out` (`extra.until`), `need_pin_setup` (no PIN on this PC yet), `wrong_login` (name or password, never which), `need_phone` (this browser may only look until it is confirmed on the phone, section 25.4), `need_danger` (a protected thing: `extra {why, act,
args}` is the `…protected` action that does it, which the app then offers), `refused` (no action does it; `msg` is the reason), `busy` (a change
or job is in the way), `failed` (`msg`: one line from the command), `timeout`.
Close codes: 4001 not allowed, 4003 locked out, 4008 no authentication in time, 4009 message too big, 1012 restarting.

## 6. Secrets and signed actions for vpc-root

The PIN, fingerprint tokens, passwords and passphrases never reach vpc-agent in the clear, and root actions cannot be invented or replayed by
it: they are sealed to vpc-root's key and signed with the device key.

### 6.1 Seal

`root_pub`: static ECDH P-256 public key of this PC's vpc-root (raw 65 bytes), pinned at pairing.

```
eph = new ECDH P-256 key;  ikm = ECDH(eph, root_pub)
key = HKDF-SHA256(ikm, salt = sid bytes, info = "vpc1 seal", 32 bytes)
seal = {"epk": b64u(eph public raw), "iv": b64u(12 random), "ct": b64u(AES-256-GCM(key, iv, plaintext, aad = lp("vpc1 seal", host)))}
plaintext (JSON) = {"n": <ms clock, strictly rising per sid>, and one of
   "pin": "…" | "bio": "<b64u token>" | "passkey": {"id","client_data","auth_data","signature"} (all b64u)
   (none of them only for `auth.pin.set` while the PC has no PIN, for an `R` action that sends a `secret`, and within `danger_minutes`),
   plus, when an action needs it, "new_pin": "…", "secret": {…}}
reply = {"iv","ct"}: AES-256-GCM as above with key = HKDF-SHA256(ikm and salt of the request's seal, info = "vpc1 seal reply", 32 bytes),
        aad = lp("vpc1 reply", host), plaintext = a JSON object
```

What is secret in an answer comes back only in the field `reply`, and its request always carries a seal, if need be one with `n` alone:

| Request | Object inside `reply` |
|---|---|
| `bio_enroll`, `unlock` with `bio` | `{"bio": "<b64u of the 32 bytes>"}`: exactly the text that goes into `bio` of the next seal |
| `vpc.pair.code` (its result is `{"reply": {…}}`) | `{"code", "expires"}` |
| `net.wifi.share` (the same) | `{"password", "qr"}` |

The app core opens the reply; `useAct` (section 17) resolves with the object inside.

### 6.2 Signed action

```
body = JSON.stringify({"sid": sid, "seq": n, "act": "net.wifi.radio", "args": {"on": false}, "seal": {…}?})   seq: 1, 2, 3 … per sid
{"t":"root","id":8,"body":body,"sig":b64u(ECDSA-SHA256(device key, lp("vpc1 act", host, sha256(body))))}
```

`sha256(body)` are the 32 bytes of the digest of `body` in UTF-8, for a body of any length (a part of `lp` ends at 65,535 bytes). With `body` and `sig` the message has to fit into
the 4 MiB of section 5; the app says so before it sends a longer one.

vpc-agent passes `body` and `sig` to vpc-root unchanged. vpc-root checks signature (over the exact bytes), `sid`, rising `seq`, unlock state, level
and, for `D`, a fresh seal (`pin`, `bio` or `passkey`; a browser with a passkey never by PIN alone). Then it runs the verb, or, for a `D` action
whose `by` is `A`, answers the agent `{"allow": {"act","args"}}` and the agent runs exactly those.

With `danger_minutes` above 0 the app sends a `D` action without `pin`, `bio` or `passkey` first; vpc-root takes it while the last proof of that
device is not older than that, and answers `need_pin` otherwise, whereupon the app asks and sends it again. What lets somebody in
(`auth.pin.change`, `vpc.pair.code`, `vpc.web.approve`) needs its own proof every time.

## 7. Levels, unlocking, sessions

| Level | Needs | Sent as |
|---|---|---|
| `L` look | a paired device; Telegram door: fresh `init_data`; browser door: unlocked, or signed in with name and password (section 25) | `req` / `sub` |
| `U` use | unlocked | `req` / `sub` |
| `R` root | unlocked, checked by vpc-root | `root` |
| `D` danger | unlocked and a fresh PIN, fingerprint or passkey for this one action (`danger_minutes` 0) | `root` with seal |

- `init_data`: verified by vpc-root with Telegram's Ed25519 key `e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d`: parse with
  `parse_qsl(strict_parsing=True, keep_blank_values=True)` (no key twice, at most 4096 bytes); drop `signature` and `hash`; message =
  `f"{bot_id}:WebAppData\n" + "\n".join(f"{k}={v}" for k,v sorted)`; verify `signature` (b64u); `user.id` in `owner_ids`;
  age at most 1 h for pairing, 12 h otherwise (-60 s allowed). Never the HMAC check.
- The **app unlock** (PIN, fingerprint or passkey) belongs to the device, not to the connection, and lives in vpc-root's memory (gone after its
  restart): a phone that unlocks with fingerprint or passkey stays unlocked **4 hours**; every other device until **15 minutes without use**, at most
  4 hours. `active`, `req`, terminal and screen input count as use.
- Browser door: a computer also asks the PIN at the first unlock of each day (`pin_days_computer`), a phone every 30 days: `unlock` with the
  passkey answers `need: "pin"`, and a PIN seal in the same session completes it (a PIN without that passkey is refused).
- Wrong PIN: the counter is written and fsynced before the check; checks run one at a time. 5 wrong from one device: that device waits 15
  minutes. 10: the device is removed. 20 on a PC within 24 h: PIN and fingerprint off until `sudo vpc pin`. A right PIN resets.
- No PIN on a PC (girni at first): everything above `L` answers `need_pin_setup`. `auth.pin.set` from any paired device (both doors, no unlock
  needed, only while no PIN exists), or `sudo vpc pin`, sets one.
- PIN: 6 to 32 characters; not one repeated character, not a straight run (`123456`, `654321`). Stored as
  `{"kdf":"scrypt","n":131072,"r":8,"p":1,"salt":"<16 bytes in hex>","hash":"<32 bytes in hex>"}` (`hashlib.scrypt(…, dklen=32,
  maxmem=256*1024*1024)`), compared with `hmac.compare_digest`. This is the format of the PIN that he chose on 23 December, which lies in mercy's
  `~/.config/claude-rc-bot/pin.json`; the installer moves it to `/var/lib/vpc/pin.json`. Nothing else reads it.
- Fingerprint: 32 random bytes made by vpc-root after a PIN unlock; vpc-root keeps only their SHA-256, for 30 days per device, and replaces
  the token at every `unlock` with it (the old one works until the new one is used). A `D` action proves itself with the same token and brings no new
  one. Telegram keeps **one** value per bot on a phone
  (`BiometricManager.updateBiometricToken(token)`, at most 1024 characters), so the app keeps the tokens of both PCs in it, as JSON
  `{"mercy":"<b64u>","girni":"<b64u>"}`: it reads the value with `authenticate()` (not needed while `isBiometricTokenSaved` is false), changes
  the entry of the one PC and writes the whole back. An entry that a PC answers with `wrong_token` is taken out the same way. Only mercy's page
  (`https://pc.docketrun.in/tg/`) offers it, for both PCs; vpc-root refuses `bio_enroll` to a device of another origin than the first of its
  `origins`, so that a page that girni delivers never gets to read mercy's token. On girni's own page he types the PIN.
- Passkey (browser door): made after approval or a PIN unlock; `rp.id` = the page's host, `userVerification: "required"`, `attestation: "none"`,
  ES256 and RS256, one passkey per PC (`user.id` = 32 random bytes per PC). The app sends `getPublicKey()` (SPKI DER) and
  `getPublicKeyAlgorithm()`, so no CBOR parsing. vpc-root checks type, challenge (random, single use, 2 minutes, bound to the sid), origin in
  `origins`, no `crossOrigin`, `rpIdHash` (SHA-256 of that origin's host), flags UP and UV, signature, and the counter when it is not 0.
- `lock_all` ends every session's unlock and fingerprint token, stops screens and input, detaches terminal views (terminals keep running),
  cancels uploads and downloads and ends every push subscription (section 19.2). No PIN: it only takes access away.
- **What the app unlocked it locks again when he leaves** (the desktop after `power.unlock`, Face Guard after `guard.unlock`). The agent core does this,
  because both actions pass through it: their handlers answer `{changed: bool, until?}`, and after `changed: true` the core calls the handler of
  `power.lock` or `guard.lock`
  - 60 s after the last screen stream of that device has closed, died or paused (`pause` comes when the app is hidden). A stream that runs again in
    time stops the countdown. For a device that opened no screen: 60 s after its last connection has closed;
  - at once when its app unlock ends (also because vpc-root was started again), on `lock_all` and on `off`, and when the agent starts and finds
    something still open in `agent-state.json`.

  Face Guard also locks by itself, 30 minutes after an unlock, when the camera does not see him (`until` = its `override_until`). So that this does not
  cut into his work from afar, the core calls the handler of `guard.unlock` again one minute before `until` while a stream of that device runs.

**Real `init_data` for the tests** (from the tests of the public library init-data-golang, not his; it verified on 23 December with the key above).
It is good for bot id 7342037359, owner id 279058397 and the time 1733584792; another bot id, a changed field or a time 13 hours later must fail:

```
user=%7B%22id%22%3A279058397%2C%22first_name%22%3A%22Vladislav%20%2B%20-%20%3F%20%5C%2F%22%2C%22last_name%22%3A%22Kibenko%22%2C%22username%22%3A%22vdkfrost%22%2C%22language_code%22%3A%22ru%22%2C%22is_premium%22%3Atrue%2C%22allows_write_to_pm%22%3Atrue%2C%22photo_url%22%3A%22https%3A%5C%2F%5C%2Ft.me%5C%2Fi%5C%2Fuserpic%5C%2F320%5C%2F4FPEE4tmP3ATHa57u6MqTDih13LTOiMoKoLDRG4PnSA.svg%22%7D&chat_instance=8134722200314281151&chat_type=private&auth_date=1733584787&hash=2174df5b000556d044f3f020384e879c8efcab55ddea2ced4eb752e93e7080d6&signature=zL-ucjNyREiHDE8aihFwpfR9aggP2xiAo3NSpfe-p7IbCisNlDKlo7Kb6G4D0Ao2mBrSgEk4maLSdv6MLIlADQ
```

**After the security review of 23 December.** (a) *Use* that puts the idle lock off is a tap, a key or an action that is logged; what a page asks by itself (`log=False`, level `L`) does not count, neither in the agent nor
in vpc-root; the page reports his hand with `active`. (b) Before the login the agent has 256 places and the door and the front 512 connections for a PC, at most 8 sockets and 16 connections for one address; a quarter of the
places is kept for addresses from which a paired device has logged in during the last 30 days, so that strangers cannot fill them all. (c) A way back that failed keeps only the steps that failed, and a newer change to the same
thing drops it, so that it can never overwrite what came later. (d) An address is compared without its port. (e) Of the five messages before the login an address that no paired device has used gets at most 5 requests in ten minutes. (f) A message says nothing about the network when it is not known.

## 8. Agent ↔ vpc-root (`/run/vpc/root.sock`)

vpc-root accepts only `SO_PEERCRED` uid equal to `uid` of its config, and uid 0 (the command `sudo vpc …`, which uses the op `admin`). Lines of
JSON, at most 4 MiB. Request `{"id":1,"op":"…",…}`, answer `{"id":1,"ok":true,"data":…}` or
`{"id":1,"ok":false,"code":"…","msg":"…","extra":{}}`; events `{"event":"…",…}` at any time on the agent's main connection. Codes as in 5.5.
That connection begins with `{"op":"events"}`, and vpc-root answers with what holds already: one `change` for each change that is pending or planned,
one `job` for each job that it knows, and `off` when it is off. So an agent that was started again knows them too.

| op | fields → data |
|---|---|
| `hello` | → `{pc, root_pub, pin_set, off, switches, registry_sha}` |
| `nonce` | → `{nonce}`, one per browser connection, valid 60 s; one that came with `web_begin` or `web_resume` stays valid until that request expires, because the approval may take 5 minutes |
| `auth` | `{nonce, device, sig, init_data?, platform, addr, origin}` → `{sid, device, unlocked_until, methods, pin_set, root_pub}` |
| `pair` | `{nonce, pub, label, platform, mac, init_data?, addr, origin}` → `{device, root_pub, mac}` |
| `web_begin`, `web_reveal`, `web_resume` | `nonce`, the fields of 5.3, `addr`, `origin` → their answers |
| `unlock` | `{sid, seal}` → `{unlocked_until, reply?, need?: "pin"}` (`reply` after a fingerprint, section 6.1; `need` when a browser must add the daily PIN) |
| `login` | `{nonce, pub, sig, browser, os, own, seal, addr, origin}` → `{device}` (section 25.2) |
| `login_pass` | `{sid, host}` → `{pass, root_pub, until}` (section 25.3) |
| `check` | `{sid}` → `{unlocked, unlocked_until, look_until, door, device}` (the agent asks before every `U` action) |
| `active` | `{sid}` |
| `end` | `{sid}` (socket closed) |
| `act` | `{sid, body, sig, opened_at}` → `{result}` or `{allow: {act, args}}` or `{change}` (section 11) |
| `passkey_options` | `{sid}` → `{challenge, rp_id, user_id, user_name, exclude, allow}` |
| `passkey_register` | `{sid, cred_id, spki, alg, client_data, auth_data}` |
| `bio_enroll` | `{sid, seal}` (seal with `pin`) → `{reply}` (section 6.1) |
| (root terminals and root files) | `term.root.attach` answers `{attach}`, `rfiles.download`/`.upload` answer `{token, offset?}` (through `act`); the agent wraps them in its own ticket or `/dl/`, `/up/` URL and then uses `term_attach` / `stream` |
| `log` | `{sid?, ev, detail}`: audit line of the agent (section 16): `use`, `change_kept`, `change_reverted` (its core; without `sid` for what it does by itself), `screen_open`, `screen_close`, `listen` (screen area), `camera` (devices area) |
| `forward` | `{app, title, body, chat?: bool}` desktop notification to the phones that want it (section 19, kind `forward`), and to the chat when none took it and `chat` is not `false`. The agent sends it while `notify.forward` is on or `read push` names `forward`; `chat` says whether `notify.forward` is on |
| `notice` | `{kind: "job"\|"disk"\|"away", text, view, tag, silent?: bool}` → `true`: something that the agent has seen, for the phones only, never for the chat (section 19.6). `text` at most 300 characters, `view` an id of `registry.PAGES` or empty for Home, `tag` at most 60 characters; more than 20 an hour: `busy` |
| `read` | `{what: "push"}` → `{wanted: [kind]}`, what at least one device wants to hear (section 19.6). `{what: "smart"\|"bmc"\|"terms"}` → harmless reads that need root: the rows `smart` of topic `slow`; girni's board as `{power_w, fans: [{label, rpm}], temps: [{label, c}]}` (cached 30 s); the root terminals, rows as in topic `terms` |
| `admin` | `{cmd, …}` from the agent (chat, topic `devices`) or `vpc`, reads and removals only: `status` → `{on, pin_set, devices: 3, browser_door: true}`; `devices` → `{rows: [{id, label, door: "tg"\|"web", phone: bool, origin, browser: "Chrome on Windows"\|null, last_used}], browser_door: bool}`; `remove {device}`, `remove_browsers`, `lock_all`, `off`, `deny_web {req}`, `close_door`, `not_me {device}` (section 25.5) → `true`. From uid 0 also `pair` → `{code, expires}`, `pin {new_pin}`, `on` and `log {verify}` |
| `term_attach` | `{sid, attach, cols, rows}` on a new connection; after `ok` the connection carries frames `[u8 type][u32 BE length][payload]`: type 0 bytes, 1 JSON (as section 13) |
| `stream` | `{sid, token}` on a new connection. A download → `{size: n\|null}` (null: a zip), and after that line the bytes until vpc-root closes. With `size: null` they come in pieces, each behind its length as 4 bytes big-endian, and a piece of length 0 is the end; a connection that closes before it was cut, and the agent then breaks the browser's download off too, so that it never looks whole. An upload → `{offset: n}`; after that line the agent sends the bytes from there and closes its writing side, and vpc-root ends with a second answer: → `{saved: path}`, → `{offset: m}` when the body ended early, or `ok: false` with `code` and `msg` (disk full, no permission). The browser gets that one (section 15) |

**Sources of `read`**, with nothing to install (both tried on 23 December). `smart`: the health page of each `/dev/nvme<n>` by `ioctl(fd, 0xC0484E41,
nvme_passthru_cmd)` (72 bytes; `opcode=2, nsid=0xFFFFFFFF, data_len=512, cdw10=0x02|(127<<16)`; in the answer byte 0 is the warning, 3 the spare %, 5
the used %, 160 the media errors; study/a7-system.md 2). Neither PC has `smartctl` or `nvme`; a disk that is no NVMe gets no row. `bmc`, only where
`/dev/ipmi0` is there (girni; else `not_supported`): `ipmitool dcmi power reading`, `ipmitool sdr type Fan` and `ipmitool sdr type Temperature` (4.6 s
together), of which lines without a number are left out.

`origin` is the `Origin` header of the browser's socket. vpc-root keeps it with the device: its host is the `rp_id` of a passkey, and for a
browser that waits for its number it says which page the **Check** button opens (section 16).

Events: `locked {sid, reason}`, `lock_all`, `change {…}`, `web_result {req, approved, device}`, `job {…}`, `off`, `on`.
`off` (from `vpc off`, the chat or the app; kept in `state.json`) is `lock_all` on this PC, and then the agent closes every browser session and stops the
door, and vpc-root refuses `auth` until `sudo vpc on`, which sends `on` and the door starts again. Like `lock_all` it ends no program: the app's
terminals with what runs in them, jobs and Claude sessions go on.
When vpc-root restarts, the agent reconnects and closes every browser session (1012), so each app authenticates anew.

## 9. Chat ↔ agent (`ctl.sock`), and the bot

One request per connection: `{"cmd": "…", "args": {}}` → `{"ok": …}` or `{"error": "…"}`. The bot calls it through a new entry of `agent.OPS`:
`async def vpc(cmd: str, args: dict | None = None) -> object` (`pc.call("vpc", 30, cmd="status")`), so girni is reached through ssh as
today. `XDG_RUNTIME_DIR` is `/run/user/<uid>` when unset (the bot service has none). No agent running: `RuntimeError("Docketrun Assist is not running on <pc>.")`.

In `status` the figures come from the agent's topics `live` and `slow`, read once (section 18: present figures also when nobody has the app open), `on`,
`devices` and `browser_door` from `admin status`, `links` from the door (section 4), the rest from the agent itself.

| cmd | args → ok |
|---|---|
| `page` | → `{"host": "pc.docketrun.in", "up": true}` at once, without figures. `up`: the virtual PC is on and has a link to the server, so its page loads |
| `status` | → `{"on": true, "links": 6, "host": "pc.docketrun.in", "cpu": 12, "ram_used": 14, "ram_total": 30, "disk_pct": 61, "temp_c": 41, "rx_bps": 210000, "tx_bps": 30000, "viewers": [{"label","door","since","screen","terminal"}], "change": null, "speed": <last result or null>, "devices": 3, "browser_door": true}` |
| `speed` | → the speed result (section 10.3 `speed.run`), takes about 25 s |
| `devices` | → the answer of `admin devices` (section 8) |
| `remove` | `{"device"}` → `true` |
| `remove_browsers`, `lock_all`, `off` | → `true` |
| `deny_web` | `{"req"}` → `true` |
| `not_me` | `{"device"}` → `true` (section 25.5) |
| `close_door` | → `true` (closes the browser door for every browser, section 5.3; only the app opens it again) |
| `chat_files` | `{"do": "open"\|"mark"\|"clear"\|"send", "id"?, "page"?, "chat"?}` → section 22.5. Refused while he has not allowed it in the app |

## 10. The registry

### 10.1 Format

One list for every part: `vpc/common/actions/<area>.py` holds `ACTIONS: list[dict]`; `vpc/common/registry.py` loads all of them
(`pkgutil.iter_modules`) and refuses a duplicate id. vpc-root, the agent and (through `ready.registry`) the app use it. Entry:

```python
{"id": "net.wifi.radio", "level": "R", "by": "R", "guard": "rev", "ask": "tap", "ask_if": {"on": False}, "args": {"on": "bool"},
 "title": "Wi-Fi on or off", "words": "wlan wireless radio", "panel": "wifi", "needs": ["wifi"],
 "before": "Turn Wi-Fi {on} on {pc}?", "after": "Wi-Fi is {on}."}
```

- `level` L/U/R/D (optional `level_shared` replaces it on a shared PC, today girni); `by` A (agent) or R (vpc-root): **every `by: R` action is
  sent as a signed `root` message**, whatever its level.
- `guard` `""`, `rev` (vpc-root: 60 s, Keep), `rev-a` (agent: 60 s, Keep), `timed`, `count` (10 s or the chosen delay, Cancel); all of them answer with a
  `change` (section 11). The tables name the case where only some calls do ("rev (off)"), and the handler or verb decides it.
- `ask` `""`, `tap` (popup) or `hold` (sheet with the PC's name, button held 1.2 s); every `D` is `hold` and always asks. `ask_if`
  `{name: value or list of values}`: the question comes only when all of it holds, else the action runs at once. A name is an argument, `pc` or
  `shared`. In the tables "tap (off)" and "tap (stop, disable)" are such conditions.
- `args` values: `bool`, `int(a..b)`, `num(a..b)`, `str(max)`, `enum(a|b)`, `list(str,max)`, `path`; a trailing `?` makes it optional.
  `registry.validate(id, args)` returns clean args or raises `ValueError`; unknown keys are refused.
- `before` and `after` may use `{pc}`, the arguments by their names (a bool reads "on" or "off") and what the page fills in through `vars`
  (`{name}`, `{why}` from the protected list, `{list}` from `power.impact`, `{note}`: a further sentence or nothing); the first letter is made a
  capital. A text must be true for every value for which it can appear, on a shared PC too, where a `D` asks for both on and off. Where a row gives one
  text per PC, `before` is `{"mercy": "…", "girni": "…", "*": "…"}` (`*`: any other PC). Where it gives none, P0 writes one of the same kind, with the
  thing and the PC in it. `after` defaults to "Done.".
- `needs`: the `caps` (5.1) without which the app greys it with the reason and the PC answers `not_supported`.
- `log`: `false` for the ids that section 16 lists; every other action leaves a line in the audit log. `panel`: the id of the page on which it stands
  (section 17), so that search can open it.
- **job** in a row: the action answers `{"job": "<id>"}` at once, as user and as root; what it finds comes as rows of that job (section 12), and it
  has no `after`.

Rows in the tables below: **id** | args | level/by | guard, ask | text. The levels of the topics (10.4) stand in `registry.TOPICS`
(`{"live": "L", …}`), the ids of the pages in `registry.PAGES`.

### 10.2 Protected things (`vpc/common/protect.py`)

`check(kind, name, op, pc, also=()) -> None | (level, why)`: `kind` is `unit`, `user_unit`, `container` (asked with its name and with its compose
project), `process` or `package`, `op` an `op` of the actions below, `signal` or, for a package, `remove`. `level` is `danger` (only the
`…protected` action does it, `D`, and its sheet shows `why`) or `refuse` (no button does it; the app shows `why`). A stopped or masked service has no
way back from afar, so what carries the link can be restarted, but not stopped. A root terminal is not bound by this list.

| Things | On | `op` | Level, `why` |
|---|---|---|---|
| `claude-rc-bot`, `vpc-root`, `vpc-agent`, pid 1 | all | stop, disable, mask, signal | refuse: "The app itself hangs on this. Use 'Turn off Docketrun Assist' under This app." |
| `user@*`, `user-runtime-dir@*` | all | stop, restart, disable, mask, signal | refuse: "The desktop, every open program and this app run in it. Use Log out or Restart under Power." |
| `NetworkManager`, `wpa_supplicant`, `systemd-resolved` | all | stop, disable, mask, signal | refuse: "Without it nobody can reach {pc} from here." |
| the same three | all | restart | danger: "The connection drops for a few seconds." |
| `warp-svc` | mercy | stop, disable, mask, signal | refuse: "Turn WARP off under VPN instead; that can go back by itself." |
| `dbus` | all | every one | refuse: "The running system does not survive that. Restart {pc} instead." |
| `gdm`; the processes `gdm*`, `gnome-session*`, `gnome-shell`, `Xorg` | all | stop, restart, disable, mask, signal | danger: "The desktop ends and every open program closes." On girni also the sentence that girni adds to `power.logout` |
| the user units `org.gnome.Shell@*`, `gnome-session*` | all | stop, restart, disable, mask | refuse: "Use Log out under Power." |
| `ssh.service`, `ssh.socket` | girni | stop, disable, mask, signal | refuse: "Only somebody at girni could undo this." |
| `systemd-timesyncd`, `chrony`, `chronyd`, `ntp`, `ntpsec`, `openntpd` | girni | stop, disable, mask | the same, as for `sys.ntp` |
| the user unit `gnome-terminal-server` | girni | stop, restart, disable, mask | refuse: "The licence app and the data uploader run in its windows. End it under Processes." |
| the packages `network-manager`, `wpasupplicant`, `systemd-resolved`, `systemd`, `dbus`, `python3`, `python3-cryptography`, `tmux`; `cloudflare-warp` on mercy, `openssh-server` on girni | all | remove | refuse: "This app and the way to {pc} need {name}." |
| what colleagues depend on, next list | girni | stop, restart, disable, mask, signal | danger, with the text there |

**What stops with a unit counts too.** systemd ends dependent units along with it, so `postgresql` on girni takes `postgresql@16-main` with it.
`stop_map(text) -> dict[str, set[str]]` reads this from `systemctl show -p Id,RequiredBy,RequisiteOf,BoundBy,ConsistsOf,PropagatesStopTo -- <units>`
(0.3 s for all services, read again once a minute), follows it to the end and keeps the services; the caller passes the entry of the unit as `also`,
and `check` answers with the strictest. **Packages:** before every apt change vpc-root runs its simulation and asks `check` for each package on a
`Remv` line; `refused` in `pkg.simulate` is the same answer.

What colleagues depend on (`GIRNI_DEPENDS`), by kind:

- services: `pm2-docketrun` (PPL COUNT, nvr-dl, cpvconverter: "counting and uploads stop"); `cvat` ("CVAT stops; its containers are removed"); `mariadb`,
  `mongod`, `postgresql@16-main`, `redis-server`, `apache2` ("databases and sites stop"); `ollama` ("AI jobs of colleagues and code indexes fail");
  `docker`, `containerd` ("all containers stop"); `docketeye`, `docketrun-license-management`, `playit` ("a service of the office stops");
  `teamviewerd`, `rustdesk`, `x2goserver` ("colleagues lose remote access");
- containers: the compose project `cvat` and the container `dva_onair_psql`, with the texts of CVAT and the databases;
- processes: `anydesk`, `rustdesk` ("colleagues lose remote access"); `DOCKET-Flask_App*`, `DOCKET-dataupload*` ("the licence app and the data uploader
  in terminal windows stop, and nothing starts them again").

**The name of a process** is the first string of `/proc/<pid>/cmdline`, the last path part of that string, or the last path part of `/proc/<pid>/exe`
where it can be read; the names in this section are patterns (`fnmatch`), and one that fits any of the three counts. Never compare with the name in
`/proc/<pid>/stat`: the kernel cuts it to 15 characters. On girni the two programs run as `DOCKET-Flask_Application-5001` and
`DOCKET-dataupload-sendviolationdata`, for the kernel `DOCKET-Flask_Ap` and `DOCKET-datauplo`.

A process is protected by its name, like the innermost unit or container of its cgroup (`/proc/<pid>/cgroup`), and like any protected process below
it: girni's terminal server and the shells in it count like the two programs that run in its windows. Of `claude-rc-bot` and `dbus` only the main
process counts, because Claude sessions run in the cgroup of the one, and programs that the session bus started in that of the other, and both must
stay endable. A container shows in the cgroup only as `docker-<id>.scope`; its name and compose project come from Docker (`GET /containers/json` over
`/var/run/docker.sock`, only `Id`, `Names` and `Labels` are read). When Docker does not answer, a process in a container is `danger` on a shared PC:
"A program in a container ends." `check_pid(pid, pc, proc="/proc", containers=docker_names)` answers all this for a running process (`containers() ->
{id: (name, project)}`, a test passes its own); `proc.*` and `windows.force_quit` use it.

On a shared PC `sys.ntp`, `sys.time`, `sys.timezone` and `sys.ssh` answer `refused` ("Only somebody at {pc} could undo this."). Suspend and
hibernate are no actions at all.

### 10.3 Actions

**Core** (`actions/core.py`: ids `auth.*`, `vpc.*`, `change.*`, `job.*`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `auth.lock` | | L/R | | Locked. |
| `auth.pin.set` | | L/R | | only while no PIN exists; the new PIN is `new_pin` in the seal |
| `auth.pin.change` | | D/R | hold | "Change the PIN of {pc}?" (seal: `pin`, `new_pin`) |
| `auth.bio.remove` | | U/R | tap | "Stop unlocking {pc} with fingerprint on this device?" |
| `vpc.devices.rename` | device str(16), label str(40) | U/R | | |
| `vpc.devices.remove` | device str(16) | U/R | tap | "Remove {label} from {pc}? It has to be paired again." |
| `vpc.devices.remove_browsers` | | U/R | tap | "Remove every browser from {pc}?" |
| `vpc.pair.code` | | D/R | hold | "Show a code that lets one more device control {pc}?" → `{code, expires}` |
| `vpc.web.approve` | number str(9) | D/R | hold | "Let the browser showing {number} control {pc}?" → "Browser connected." |
| `vpc.web.door` | open bool | U/R | | |
| `vpc.login.get` | | U/R | | query → `{set: bool, user, since, control: phone\|pin, hold: bool, key, shows: [host], trusts: host\|null}` (section 25) |
| `vpc.login.set` | | D/R | hold | "Use this name and password at the address of {pc}? Browsers that signed in before have to sign in again." → "Web login set." (seal: `secret` `{user, password}`) |
| `vpc.login.off` | | U/R | hold | "Switch the web login of {pc} off? Browsers that came in with the password are signed out." → "Web login off." |
| `vpc.login.control` | way enum(phone\|pin) | D/R | hold | "Change how a new browser gets control of {pc}?" |
| `vpc.login.trust` | host str(100), key str(88), on bool | D/R | hold | "Let browsers that signed in at {host} look at {pc}? To control it they still need the PIN of {pc}." |
| `vpc.login.show` | host str(100), root_pub str(88)? | R/R | | the login PC keeps the key of that PC and gives passes for it; without `root_pub` no longer |
| `vpc.lock_all` | | L/R | tap | "Lock everything? Screens and terminal views end; terminals keep running." → "Locked." The app runs it on every PC that it is connected to |
| `vpc.off` | | U/R | hold | "Turn Docketrun Assist off on {pc}? The app no longer reaches {pc}; its terminals and programs go on running. Only `sudo vpc on` at the PC turns it on again.{note}" (`{note}`: ui-shell.md 7) |
| `vpc.audit` | before int?, limit int(1..200) | U/R | | query → `{rows: [{seq, ts, device, label, ev, detail}], more: bool}`, newest first; with `before` only rows with a smaller `seq` (section 16) |
| `vpc.prefs.set` | key str(40), value str(4000) (JSON text) | U/A | | pins, order, haptics, search use counts (sent back after the unlock, 5.4) |
| `change.keep` / `change.undo` | id str(24) | U/A | | agent changes |
| `change.keep_root` / `change.undo_root` | id str(24) | R/R | | vpc-root changes |
| `job.cancel` / `job.cancel_root` | id str(24) | U/A, R/R | tap | "Stop {title} on {pc}?" |

`auth.lock` is `L` but run by vpc-root, so the app sends them as `root` messages too: the rule is "`by` R → `root`".

**System** (`actions/system.py`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `proc.signal` | pid int, start int, sig enum(term\|kill) | U/A | tap | own processes. "End {name} (pid {pid}) on {pc}?" → "Signal sent."; `need_danger` for protected ones |
| `proc.signal_any` | same | R/R | tap | other users' and root's; the same |
| `proc.protected` | same | D/R | hold | "End {name} on {pc}? {why}" |
| `proc.nice` / `proc.nice_any` | pid, start, nice int(-20..19) | U/A, R/R | | user may only raise |
| `proc.ionice` | pid, start, class enum(idle\|best) | U/A | | |
| `svc.user` | unit str(200), op enum(start\|stop\|restart\|enable\|disable) | U/A | tap (stop, disable) | "{op} {unit} on {pc}?"; `refused` for protected units |
| `svc.system` | unit, op enum(start\|stop\|restart\|enable\|disable\|mask\|unmask) | R/R | tap | "{op} {unit} on {pc}?"; `need_danger` or `refused` for protected units |
| `svc.protected` | same | D/R | hold | "{op} {unit} on {pc}? {why}" |
| `container.op` | id str(64), op enum(start\|stop\|restart) | R/R | tap (stop) | "{op} {name} on {pc}?" |
| `container.protected` | same | D/R | hold | "{op} {name} on {pc}? {why}" |
| `pm2.op` | id int(0..9999), name str(100), op enum(start\|stop\|restart) | U/A (`level_shared` D) | tap (stop, restart) | mercy: "{op} {name} on {pc}?" girni: "{op} {name} on {pc}? Colleagues use it: counting or uploads wait until it runs again." Needs `pm2` |
| `pkg.simulate` | op enum(upgrade\|install\|remove), names list(str,200)? | L/A | | query → `{install:[], remove:[], upgrade:[], refused: str?}`; with `refused` (a protected package would go, 10.2) the three `pkg.apt` changes answer `refused` too. The commands stand below this table |
| `pkg.apt.refresh` | | R/R | | job |
| `pkg.apt.upgrade` | names list(str,500)? | D/R | hold | "Upgrade {n} packages on {pc}? {warning}" job |
| `pkg.apt.install` | names list(str,50) | D/R | hold | "Install {list} on {pc}?" job |
| `pkg.apt.remove` | names list(str,50) | D/R | hold | "Remove {list} from {pc}?" job |
| `pkg.snap.refresh` | name str(60)? | R/R (`level_shared` D) | tap | job |
| `pkg.snap.install` | name str(60), classic bool? | D/R | hold | "Install the snap {name} on {pc}?" job. `classic`: the snap asks for full access to the PC (snapd names it in its refusal, and the page then offers it) |
| `pkg.snap.remove` | name str(60) | D/R | hold | job |
| `pkg.firmware.update` | device str(64) | D/R | hold | "Update firmware on {pc}? Do not switch it off while it runs." job |
| `power.lock` | | U/A | tap (shared) | "Lock the screen of {pc}?{note}" → "Screen locked." (`{note}`, here and for `power.screen_off`: " Somebody used it 3 min ago.", from `idle_s` of the topic `sessions`) |
| `power.unlock` | | D/A | hold | "Unlock {pc}'s desktop? Anybody at the screen can use it." → `{changed}` (section 7) |
| `power.screen_off` | | U/A | tap (shared) | "Switch the screens of {pc} off?{note}" |
| `power.screen_on` | | U/A | | |
| `power.profile` | name enum(performance\|balanced\|power-saver) | U/A | | |
| `power.impact` | | U/A | | query → `{running: [{name, why}], users: [{user, idle_s}]}`: what of `GIRNI_DEPENDS` runs now, who is logged in. The app asks it before Log out, Restart and Power off and fills `{list}` with the names |
| `power.logout` | | D/A | hold | mercy: "Log out of {pc}? Apps close and the PC waits at the login screen. From here you reach its screen, windows and desktop settings again only when somebody logs in at the PC or it is restarted." girni adds: "The licence app and data uploader in terminal windows stop and do not start again." |
| `power.reboot` | delay_min enum(0\|1\|5\|15\|60) | D/R | count, hold | mercy: "Restart mercy? It waits for the disk password at its own keyboard. You cannot bring it back from here." girni: "Restart girni? These programs stop: {list}. The two in terminal windows do not start again by themselves." |
| `power.off` | delay_min same | D/R | count, hold | mercy: "Switch mercy off? It cannot be switched on from here." girni: "Switch girni off? The signal from mercy that should switch it on again has never been tried, so it may stay off until somebody presses its button." |
| `power.cancel` | | U/R | | "Cancelled." |
| `power.wake` | name str(20), one of `caps.wake` | U/A | tap | "Switch {name} on? {pc} sends it a signal over the local network. This has never been tried: if {name} does not answer after 3 minutes, somebody has to press its button." → "Signal sent." Needs `wake` |
| `user.add` | name str(32), full str(64)?, admin bool | D/R | hold | password in `secret.password` |
| `user.delete` | name, remove_files bool | D/R | hold | never the agent's user, never the last sudo user |
| `user.admin` | name, on bool | D/R | hold | never the agent's user |
| `user.password` | name | D/R | hold | `secret.password`; refused for the desktop user: "sudo for Claude uses the stored password." |
| `sys.autologin` | on bool | D/R | hold | "Turn automatic login {on} on {pc}? While it is off, there is no desktop after a restart until somebody logs in." |
| `sys.ntp` | on bool | R/R | tap | mercy only |
| `sys.time` | iso str(25) | D/R | hold | mercy only |
| `sys.timezone` | zone str(64) | D/R | hold | mercy only |
| `sys.hostname` | pretty str(64) | R/R | | display name only |
| `sys.ssh` | on bool | D/R | hold | mercy only (with `ssh.socket`) |
| `sys.auto_updates` | on bool | R/R (`level_shared` D) | tap | mercy: "Turn automatic updates {on} on {pc}?" girni: "Turn automatic updates {on} on girni? While they are on, girni installs security updates by itself, under the running work of colleagues." `/etc/apt/apt.conf.d/20auto-upgrades` (on both PCs they are on today); on is `refused` with `updates: list_only` |
| `sys.report_problems` | value enum(never\|ask\|auto) | R/R | | |
| `sys.connectivity_check` | on bool | R/R | | NetworkManager |

**Package commands.** The sheet shows what the agent simulates and vpc-root then runs it, so both use the same line. No terminal, stdin closed,
`LC_ALL=C DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l`:

| Action | Command |
|---|---|
| `pkg.apt.refresh` | `apt-get update` |
| `pkg.apt.upgrade` | `apt-get -y OPTS dist-upgrade`, with `names` `apt-get -y OPTS install --only-upgrade -- <names>` |
| `pkg.apt.install`, `pkg.apt.remove` | `apt-get -y OPTS install -- <names>`, `apt-get -y OPTS remove -- <names>` |
| `pkg.snap.refresh`, `.install`, `.remove` | `snap refresh [-- <name>]`, `snap install [--classic] -- <name>`, `snap remove -- <name>` |
| `pkg.firmware.update` | `fwupdmgr update <device> -y --no-reboot-check --no-unreported-check --no-metadata-check` |

`OPTS` is `-o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold -o DPkg::Lock::Timeout=60`: changed settings files stay as they are, and
another running apt is waited for. The simulation is the same line with `-s -o Debug::NoLocking=1` in place of `-y`; vpc-root runs it once more itself for
`protect` (10.2). There is no `autoremove`, and none of these commands restarts the PC.

**Network and speed** (`actions/network.py`). `rev` changes apply only one at a time (`busy`). On a shared PC every change below that is `R`
is `D` instead (the registry carries `level_shared: "D"`), and vpc-root enforces it.

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `net.public_ip` | | L/A | | query |
| `net.ping` | host str(253) | L/A | | query; host is a name or address, never starting with `-` |
| `net.history` | iface str(16), period enum(hour\|day\|month) | L/A | | query → `{since, rows: [{start, rx, tx}]}`, oldest first, from the agent's own record (ui-settings.md 1) |
| `net.ports` | | R/R | | query `ss -tulpn` → `{rows: [{proto: tcp\|udp, addr, port, process, pid, user}]}` |
| `net.firewall.status` | | R/R | | query → `{active, default_in: allow\|deny\|reject, rules: [{op: allow\|deny, port, proto, from}], ssh_allowed, would_close: [{port, proto, process}]}`; a `port` that is not a number (a range, an app's name) is only shown. `would_close`: what listens for other PCs now, has no allow rule and is not published by Docker (Docker goes past this firewall) |
| `net.wifi.scan` | | R/R | | |
| `net.wifi.connect` | uuid str(36) | R/R | rev, tap | "Switch {pc} to {name}? It goes back in 60 s unless you keep it." |
| `net.wifi.join` | ssid str(64) b64u, hidden bool | R/R | rev, tap | password in `secret.password` |
| `net.wifi.forget` | uuid | R/R | tap (rev if active) | "Forget {name} on {pc}?" |
| `net.wifi.share` | uuid | D/R | hold | "Show the password that {pc} has for {name}?" → `{password, qr}` (never logged) |
| `net.wifi.radio` | on bool | R/R | rev (off), tap (off) | "Turn Wi-Fi {on} on {pc}?" → "Wi-Fi is {on}."; off is refused while Wi-Fi is the only link: "Use 'Off for a while'." |
| `net.wifi.off_for` | minutes enum(1\|5\|15) | R/R | timed, hold | "Wi-Fi off on {pc} for {minutes} min? {pc} cannot be reached until it is back." |
| `net.airplane_for` | minutes same | R/R | timed, hold | Wi-Fi and Bluetooth |
| `net.device.set` | iface str(16), up bool | R/R | rev if uplink, tap | "Turn the port {iface} {up} on {pc}?" |
| `net.ip.set` | uuid, method enum(auto\|manual), address str(45)?, prefix int(8..32)?, gateway str(45)?, dns list(str,3)? | R/R | rev, tap | "Change the address of {name} on {pc}?{note} It goes back in 60 s unless you keep it." (`{note}`: " New: 192.168.1.20/24." or " It gets its address by itself.") |
| `net.dns.set` | uuid, auto bool, dns list(str,3)? | R/R | rev | |
| `net.ipv6.set` | uuid, method enum(auto\|disabled) | R/R | rev | |
| `net.mac.set` | uuid, mac str(17) (`permanent`, `random`, `stable` or an address) | D/R | rev, hold | |
| `net.autoconnect` | uuid, on bool, priority int(-999..999) | R/R | tap (off) | "Turn joining {name} by itself {on} on {pc}? While it is off, {pc} does not come back to it after a lost signal or a restart." |
| `net.metered` | uuid, value enum(yes\|no\|unknown) | R/R | | |
| `net.hotspot.start` | ssid str(32) | R/R | rev, tap | `secret.password`; `not_supported` while the card is the only link |
| `net.hotspot.stop` | | R/R | | |
| `net.vpn.up` / `net.vpn.down` | uuid | R/R | rev (timer), tap | |
| `net.vpn.import` | kind enum(wireguard\|openvpn), name str(32) | D/R | rev (timer armed before the import), hold | file in `secret.file` (b64u) |
| `net.vpn.delete` | uuid | R/R | tap | |
| `net.warp` | on bool | R/R | rev, tap | mercy |
| `net.proxy.set` | mode enum(none\|manual\|auto), http str(260)?, https str(260)?, socks str(260)?, url str(400)? | U/A | | gsettings |
| `net.hosts.set` | add list(str,20)?, remove list(str,20)? (entries `ip name`) | R/R | rev (timer), tap | |
| `net.firewall.enable` | on bool | R/R | rev (timer), hold | "Turn the firewall {on} on {pc}?{note}", for on with the ports of `would_close`: " Other PCs then no longer reach: 3000 (node), 11434 (ollama) …" The way back does not help here, because the app's own link goes outwards and Keep works. Refused without an allow rule for port 22 |
| `net.firewall.rule` | op enum(allow\|delete), port int(1..65535), proto enum(tcp\|udp), from str(45)? | R/R | rev (timer), tap | |
| `speed.run` | | L/A | tap (shared) | "Run a speed test on {pc}? It uses about {mb} MB and fills the line for 20 s." |
| `speed.history` | | L/A | | last 30 results |

Speed result: `{"time","iface","link","colo","idle_ms","jitter_ms","loss_pct","down_mbps","up_mbps","loaded_down_ms","loaded_up_ms",
"bytes_down","bytes_up"}`. One test per PC at a time; `busy` while a screen stream runs. Both PCs share one line, so the app greys Run on one PC
while the topic `speed` of the other shows a running test.

**Bluetooth, sound, media, printers, cameras, drives** (`actions/devices.py`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `bt.power` | on bool | U/A | rev-a (off, while a keyboard or mouse hangs on it), tap (off) | "Turn Bluetooth {on} on {pc}?{note}" → "Bluetooth is {on}." (`{note}`: " {names} stops working.") |
| `bt.discoverable` | on bool | U/A | | 180 s |
| `bt.scan` | on bool | U/A | | stops after 60 s |
| `bt.pair` / `bt.connect` / `bt.disconnect` | address str(17) | U/A | | |
| `bt.trust` / `bt.block` | address, on bool | U/A | | |
| `bt.forget` | address | U/A | tap | "Forget {name} on {pc}?" |
| `bt.answer` | ask str(24), ok bool, value str(16)? | U/A | | answers an `ask` `{id, kind: pin\|passkey\|confirm\|authorize\|show\|done, device, name, value?}` (`done`: the PC withdraws it, close the sheet) |
| `sound.volume` | kind enum(sink\|source\|stream), ref str(200), value num(0..1.5) | U/A | | above 1.0 only with over-amplification on |
| `sound.mute` | kind, ref, on bool | U/A | | |
| `sound.balance` | kind enum(sink\|source), ref, value num(-1..1) | U/A | | devices with two channels |
| `sound.default` | kind enum(sink\|source), ref | U/A | tap (source, on mercy) | "Make {name} the microphone of {pc}? This changes the pinned one." |
| `sound.port` | kind enum(sink\|source), ref, port str(100) | U/A | | |
| `sound.profile` | card str(200), profile str(100) | U/A | | |
| `sound.move` | stream int, sink str(200) | U/A | | |
| `sound.test` | ref str(200), side enum(left\|right\|both) | U/A | | tone 1 s |
| `sound.overamp` | on bool | U/A | | |
| `media.do` | player str(200), op enum(playpause\|next\|previous\|stop\|seek\|volume), value num? | U/A | | |
| `print.pause` / `print.resume` | printer str(100) | U/A | | |
| `print.cancel` | job str(100) | U/A | tap | |
| `print.testpage` | printer | U/A | tap | "Print a test page on {printer} from {pc}?" |
| `print.file` | printer, path | U/A | | |
| `print.default` | printer | U/A | tap | `/usr/sbin/lpadmin -d` (both users are in `lpadmin`) |
| `print.remove` | printer | U/A | hold | "Remove {printer} from {pc}? A new printer is added in a window on the PC." `lpadmin -x` |
| `cam.snapshot` | id str(100) | U/A | | → `{jpeg}` (b64u); audit line `camera` |
| `drive.mount` / `drive.unmount` | id str(100) | U/A | | through `systemd-run --user udisksctl --no-user-interaction` |
| `drive.eject` / `drive.poweroff` | id | U/A | tap | |
| `drive.unlock` | id | R/R | | `secret.passphrase` |

Only drives that are USB or removable, with media and not marked system, offer actions.

**Desktop** (`actions/desktop.py`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `settings.list` | panel str(40) | U/A | | query → rows (10.5) |
| `settings.index` | | U/A | | query → `[{id, label, panel, words}]` for search |
| `settings.set` | id str(80), value str(2000) (JSON text) | U/A | rev-a for rows marked `rev`; tap for rows marked `tap` | |
| `settings.reset` | id | U/A | tap | "Reset {label} on {pc} to the default?" |
| `display.apply` | layout str(4000) (JSON: `[{connector, mode, x, y, scale, transform, primary, enabled, mirror_of?}]`) | U/A | rev-a, tap | "Apply the new display settings to {pc}? They go back in 60 s unless you keep them." Keep also saves them for the next login (ui-settings.md 3) |
| `apps.icons` | ids list(str,100) | U/A | | query → `{id: data URL}` |
| `apps.launch` | id str(200), paths list(path,20)? | U/A | | |
| `apps.open` | target str(2000) | U/A | | `http(s)` URL or a path |
| `apps.autostart` | id, on bool | U/A | tap | |
| `apps.default` | type str(100), id str(200) | U/A | | `browser`, `mail`, `calendar`, `music`, `video`, `photos` or a MIME type |
| `apps.permissions` | id str(200) (of the topic `apps`) | U/A | | query → `{portal: [{app, table, id, allow}], snap: [{snap, plug, connected}]}`: what this app may do now. A row holds the arguments of the action that changes it, one of the next two (`connected` is its `on`) |
| `apps.permission` | app str(200), table enum(background\|screenshot\|wallpaper\|gnome\|devices\|location), id str(40), allow bool | U/A | tap | portal permission store (ui-settings.md 3) |
| `apps.snap_connect` | snap str(60), plug str(120), on bool | R/R | tap | |
| `windows.activate` / `windows.minimize` / `windows.close` | id int | U/A | | `close` asks the program, which may ask back on the PC's screen (GNOME Terminal does while something runs in it) |
| `windows.force_quit` | id int | U/A | hold | "Force quit {title} on {pc}? Unsaved work is lost." Ends the window's process; for a protected one `need_danger` with `proc.protected` |
| `clip.get` | | U/A | | → `{text}` (only on request) |
| `clip.set` | text str(100000) | U/A | | "Copied to {pc}." |
| `notify.send` | title str(120), text str(1000) | U/A | | |
| `notify.forward` | on bool | U/A | tap (on) | not on a shared PC (colleagues' messages). "Forward {pc}'s notifications to your chat?" |
| `guard.lock` | | U/A | | Face Guard, mercy |
| `guard.unlock` | | D/A | hold | "Unlock Face Guard on {pc}? The screen shows the desktop to anyone in the room." → `{changed, until}` (section 7) |
| `color.set` | device str(200), profile str(200)?, enabled bool? | U/A | | `colormgr` |
| `sys.sharing` | service enum(rdp\|vnc\|rygel), on bool | D/A | hold | "Turn {service} {on} on {pc}? While it is on, others can use this desktop or its files through it." (`grdctl`, user units; `vnc` only on X11) |

**Files** (`actions/files.py`). Paths are absolute. A name that is not UTF-8 is listed with `b` (b64u of its bytes) and sent back as `<argument>_b` in
place of the argument (`path_b`, `dest_b`; `items_b` for those of a list). `mode` is a text as `"0644"`, `b64` standard base64.

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `files.list` | path path, hidden bool, sort enum(name\|size\|mtime), desc bool, page int(0..100000) | U/A | | → `{path, parent, entries:[{name, b?, type: dir\|file\|link\|other, size, mtime, mode, owner, target?, kept?: {of, title}}], total, page_size: 200}`. A version that a save left beside a file (`.<name>.<8 hex>.vpc-part`, section 23) is listed also without `hidden`, with `kept`: the page shows `title` ("Your text of 14:31") instead of the name; he opens or deletes it |
| `files.stat` | path | U/A | | → `{path, name, type, size, mtime, mode, owner, group, target?, mime, can_read, can_write}` |
| `files.read` | path, offset int, limit int(1..262144), tail bool | U/A | | → `{text?, b64?, size, binary, sha256?}` (sha256 when the whole file was read) |
| `files.places` | | U/A | | → `{rows: [{id: home\|projects\|downloads\|trash\|drives\|root, name, path}]}` what the Files tab offers at its top, in this order; `trash` and `drives` without a path |
| `files.preview` | path, page int? | U/A | | → `{data_url, pages?}` image, PDF page or video still |
| `files.mkdir` | path | U/A | | |
| `files.rename` | path, name str(255) | U/A | | never overwrites |
| `files.copy` / `files.move` | items list(path,500), dest path, overwrite bool | U/A | | job |
| `files.trash` | items | U/A | tap | "Move {n} to the trash of {pc}?" On girni: "girni empties the trash every 10 minutes." |
| `files.trash_list` | | U/A | | |
| `files.restore` | uris list(str,500) | U/A | | |
| `files.trash_empty` | | U/A | hold | "Empty the trash of {pc}? What lies in it is gone for good." |
| `files.delete` | items, typed str(255)? | U/A | hold | "Delete {n} on {pc} for good?" `typed` = folder name when a folder is included, with several that of the first |
| `files.chmod` | items, mode str(4), recursive bool, typed str? | U/A | tap | |
| `files.search` | root path, q str(200), content bool | U/A | | job; rows `{path, type, size, mtime, line?, text?}` (`line` and `text` with `content`) |
| `files.du` | path | U/A | | job; rows `{path, bytes}` |
| `files.upload` | dir path, name str(255), size int, mtime int (the file's `lastModified`, ms), overwrite bool | U/A | | → `{url: "/up/<token>", offset, id}` (section 15; `id` as in the topic `transfers`) |
| `files.download` | items | U/A | | → `{url: "/dl/<token>", name, id}` (folder or several: zip) |
| `files.room` | path | U/A | | query → `{free, total}` of the disk on which it lies |
| `files.to_chat` | items list(path,50) | U/A | tap | "Send {n} files from {pc} to your chat? Telegram keeps a copy of them.{others}" job (section 22.5). `{others}`: " Everybody who can log in to girni can fetch it too." It names the shared PCs of `pcs.json`, which hold the bot's token; with none it is empty. The registry fills it in (`for_pc`), as `{root}` |
| `transfers.cancel` | id str(16) | U/A | | stops it and deletes what has come so far |
| `transfers.clear` | | U/A | | takes what is over off the list |
| `chat.folder` | path, on bool | U/A | tap (on) | "Let files from the chat be saved in {name} on {pc}?" |
| `vpc.chat.files` | minutes enum(5\|15\|60) | D/R | hold | "Let the chat list and take files of {pc} for {minutes} min? Whoever has your Telegram open can do it too.{others}" (`{others}` as for `files.to_chat`) |
| `chat.files` | | U/A | | whether the chat may take files of this PC now: → `{until: time of day\|null}`; not logged |
| `vpc.chat.close` | | L/R | | the chat takes no more files: → `{until: null}`; no question and no PIN, also while locked, because it only takes something away |
| `rfiles.list`, `.stat`, `.read`, `.mkdir`, `.rename`, `.copy`, `.move`, `.delete`, `.chmod`, `.search`, `.du`, `.upload`, `.download` | as `files.*` | R/R | as `files.*` | as root, with the same answers |
| `rfiles.write` | path path, text str(262144), sha256 str(64) | R/R | | saves a text file as root that was read whole, unless it changed since; `sha256` empty makes a new file. There is no `files.write`: as the user the editor saves (section 23) |
| `rfiles.chown` | items, owner str(64), group str(64), recursive bool, typed str? | R/R | tap | never follows links |

**Code** (`actions/code.py`, section 23, `panel` `files`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `code.open` | path | U/A | | → `{path, dir, text?, size, mtime, sha256?, can_write, secret, project: {root, name, git: bool}}`; for a folder `dir: true` and only `path` and `project` |
| `code.save` | path, text str(2097152), sha256 str(64) | U/A | | → `{size, mtime, sha256, secret}`; `busy` when the file is another one than `sha256` says; `sha256` empty: a new file, never over one that is there |
| `code.names` | root path | U/A | | → `{names: [str], more: bool}` every file of the project, relative to `root`, at most 50,000 |
| `code.search` | root path, q str(200), case bool, word bool, regex bool, only list(str,10) | U/A | | job; rows `{path, line, col, len, text}` |
| `code.diff` | path, base enum(head\|index) | U/A | | → `{old, new, from?}`, each a text or null (section 23.3) |

**Terminals** (`actions/terminal.py`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `term.folders` | | U/A | | → recent folders, project folders, home |
| `term.new` | folder path?, title str(60)?, cols int(10..500), rows int(5..300) | U/A | | → `{id}` |
| `term.attach` | id str(12), cols, rows | U/A | | → `{ticket}` for `/ws/term` |
| `term.history` | id, lines int(1..10000) | U/A | | → `{text}` |
| `term.paste` | id, text str(1000000) | U/A | | |
| `term.rename` | id, title str(60) | U/A | | |
| `term.close` | id, everything bool | U/A | tap | "Close {title} on {pc}? What runs in it stops." (`everything`: also what it started) |
| `term.root.new` | as above | D/R | as above | a new root terminal: a fresh finger or PIN each time, because it can do whatever a `D` action does |
| `term.root.attach`, `term.root.history`, `term.root.paste`, `term.root.rename`, `term.root.close` | as above | R/R | as above | a root terminal of vpc-root |

**Screen** (`actions/screen.py`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `screen.open` | monitor str(40), codecs list(str,8), maxw int(320..3840), fps int(1..30), kbit int(200..12000), audio bool, rtc bool | U/A | | → `{ticket}` for `/ws/screen` |

Keys, pointer and clipboard of the screen go over its socket (section 14), not as actions.

**Claude and GitHub** (`actions/claude.py`). All need `claude`. They run the bot's own functions; what they do stands in section 21.

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `claude.projects` | | U/A | | query → `{root, names: [str]}` |
| `claude.project` | name str(300) (`""`: the home folder) | U/A | | query → `{label, session, chats: [{id, title, mtime}]}`; `session` is a row of `claude_session` or null |
| `claude.open` | name str(300), chat str(64)? | U/A | | job; its one row `{key, url, state: running\|exited\|stopped, reused, tail}` |
| `claude.stop` | key str(10) | U/A | tap | "Stop Claude in {name} on {pc}? Its chats end, which can take a minute." job |
| `claude.clear` | key str(10) | U/A | | takes a session off the list that has ended by itself |
| `claude.stop_older` | before int | U/A | tap | "Stop the sessions on {pc} that still use the old account? Their chats end." job; its one row `{stopped}` |
| `claude.account` | | U/A | | query → `{claude: "email (plan)" \| null, github: "user" \| "" \| null}` (`""`: none that GitHub accepts, null: no answer) |
| `claude.login` | email str(200) | U/A | tap | mercy: "Log {pc} in to another Claude account? The present login stays until the new one works." girni: "Log {pc} in to another Claude account? The present login stays until the new one works. Everybody who uses Claude on {pc} then works with it." → `{url}` |
| `claude.login_code` | text str(1100) | U/A | | → `{result: ok\|failed\|pending\|gone, screen, at, running: int}` |
| `github.login` | | U/A | tap | "Log {pc} in to GitHub anew? The present login stays until the new one works." → `{code, url}` |
| `github.result` | code str(9) | U/A | | query → `{state: ok\|failed\|pending\|gone, user, screen}` |

**Notifications on this device** (`actions/push.py`). They always mean the device that sends them; what they do stands in section 19.

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `push.get` | | L/R | | query → `{key, sub, kinds, quiet, all}` |
| `push.set` | kinds list(str,10), quiet str(11)? | U/R | | with a new subscription in `secret.{endpoint, p256dh, auth}` → the answer of `push.get` |
| `push.off` | | U/R | | |
| `push.test` | | U/R | | → "Sent." or `failed` with what the push service said |

### 10.4 Topics

`sub` returns `res` at once, then `ev` at the interval (and once right away). When a reading fails later, the agent sends `{"t":"res","id":<id of the sub>,"ok":false,"code","msg","extra"}` once per new error and goes on reading; the app shows the error with the last values greyed, and the next `ev` ends it. The level is that of the screen that shows it; in the browser
door everything needs the unlock. Topics are served by the agent area of their subject (section 18): `devices` and `jobs` by the agent core,
`monitors` by the screen, `terms` by the terminal, `net` to `speed` by network, `bt` to `drives` by devices, `displays`, `apps`, `windows` and
`guard` by desktop, the others by system. `protect` in a row is the answer of `protect.check` (10.2).

| topic (args) | level | every | data |
|---|---|---|---|
| `live` | L | 1 s | `{cpu:{pct, cores:[pct], mhz, load:[1,5,15], temp_c}, mem:{total, used, swap_total, swap_used, pressure}, gpu:[{name, util, mem_used, mem_total, temp_c, watts, fan_pct, procs?:[{pid, name, mem}]}], disk:{read_bps, write_bps}, net:{rx_bps, tx_bps}, uptime_s}` (`procs`: NVIDIA only) |
| `slow` | L | 10 s | `{disks:[{mount, fs, total, used}], temps:[{label, c}], fans:[{label, rpm?, pct?}], smart:[{dev, used_pct, spare_pct, media_errors, warning}], power_w?, claude_sessions}` (`power_w`: girni's board; `claude_sessions`: panes of `tmux -L claude-rc`) |
| `identity` | L | once | `{os, kernel, cpu, threads, ram_total, gpus:[str], boot_at, reboot_required:[str]}` |
| `procs` `{sort, q, tree}` | L | 2 s | `{total, rows:[{pid, ppid, start, name, user, cpu, rss, nice, unit, own, cmd?, protect?: [level, why]}]}` top 60 and matches; `cmd` only when unlocked, with secrets masked |
| `services` `{scope: system\|user, q, state?}` | U | 5 s | `{rows:[{unit, desc, active, sub, enabled, mem, protect?: {op: [level, why]}}], failed}` |
| `timers` | U | once | `{rows:[{timer, unit, active, enabled, next, last}]}` |
| `journal` `{unit?, user_unit?, priority?, boot?, q?, follow, before?}` | U | stream, batched 500 ms | `{rows:[{t, prio, unit, msg}], skipped, cursor}` (at most 200 rows a batch; `cursor` of the oldest row is the `before` of an earlier page) |
| `containers` | U | 3 s | `{rows:[{id, name, image, state, status, project, cpu, mem, ports: [str], protect?: [level, why]}]}` (`ports` as `0.0.0.0:8080->80/tcp`) |
| `container_logs` `{id, follow}` | U | stream, batched 500 ms | `{rows:[{t, stream: out\|err, line}], skipped}` |
| `pm2` | U | 5 s | `{rows:[{id, name, status, restarts, cpu, mem}]}`; nothing else of `pm2 jlist` leaves the program, because it prints every environment variable |
| `updates` | L | once, cached 10 min | `{apt:[{name, from, to, security}], snap:[{name, version}], firmware:[{device, name, from, to}], reboot_required:[str], auto: bool, listed_at}` (`auto`: automatic updates are on) |
| `sessions` | L | 5 s | `{rows:[{id, user, type, state, remote, locked, idle_s}]}` |
| `users` | U | once | `{rows:[{name, uid, full, admin, shell}]}` |
| `net` | L | 2 s | `{devices:[{iface, type, state, connection, uuid, mac, speed_mbps, rx_bps, tx_bps, ip4, ip6, gateway, dns, uplink, readonly?}], wifi:{enabled, ssid, signal, bitrate, freq}\|null, connectivity, warp, proxy:{mode,…}, hotspot:{active, ssid}}` |
| `wifi` | L | 10 s | `{rows:[{ssid, ssid_b64, signal, security, freq, saved_uuid, active}]}` (names are strangers' text) |
| `net_saved` | L | 5 s | `{rows:[{uuid, name, type, autoconnect, priority, active, device, metered, ipv4:{method, address?, prefix?, gateway?, dns, auto_dns}, ipv6:{method}, mac}], hosts:[{ip, name}]}` (`hosts`: the entries of `/etc/hosts`) |
| `netuse` | U | 2 s | `{apps:[{name, kind: process\|service\|container\|app, up_bps, down_bps, sockets}], other:{up_bps, down_bps}}` programs TCP only, containers all of it; `other` = the interfaces minus the sum, never below 0 (sources: ui-settings.md 1) |
| `speed` | L | while running | `{phase: idle\|ping\|down\|up\|done, mbps, bytes, result?}` |
| `bt` | L | on change | `{present, powered, discoverable, pairable, scanning, devices:[{address, name, icon, paired, trusted, connected, rssi, battery}]}` |
| `sound` | L | on change | `{server, sinks:[{ref, name, volume, balance?, mute, default, ports:[{ref, name, available}], port}], sources:[…], streams:[{index, app, sink, volume, mute}], cards:[{ref, name, profile, profiles:[{ref, name, available}]}], overamp}` |
| `media` | L | 2 s | `{players:[{player, name, status, title, artist, position_ms, length_ms, can:{next, previous, seek, pause}}]}` |
| `printers` | L | 5 s | `{rows:[{name, state, reason, default, jobs:[{id, title, user, size}]}]}` |
| `cameras` | L | once | `{rows:[{id, name}]}` |
| `drives` | L | on change | `{rows:[{id, name, bus, size, fs, mounted_at, removable, ejectable, locked, system}]}` |
| `displays` | L | on change | `{serial, monitors:[{connector, vendor, product, serial, name, modes:[{id, w, h, hz, scales}], mode, x, y, scale, transform, primary, enabled}], layout_mode}` |
| `apps` | U | once | `{rows:[{id, name, running, autostart}]}` |
| `windows` | U | 2 s | `{rows:[{id, title, app, pid, monitor, focused, minimized}], reason?}` |
| `guard` | L | 2 s | `{state, reason, since, paused_until, camera, faces:[{name, score}]}` (mercy; `camera` and `faces` as the chat shows them) |
| `claude` | U | 5 s | `{rows:[{key, label, folder, dead}]}` the sessions of Claude (section 21) |
| `claude_session` `{key}` | U | 3 s | `{key, label, folder, dead, since, url, tail}` or `{gone: true}` |
| `transfers` | U | 1 s | `{rows:[{id, dir: up\|down, name, folder, size, done, state: running\|waiting\|done\|failed\|cancelled, via: app\|chat, device, started, ended, code?}]}` newest first, at most 100 (section 22.1) |
| `code_files` `{paths}` | U | 3 s | `{rows:[{path, sha256, size, mtime}\|{path, gone: true}]}` the files that are open in the editor, at most 12 |
| `git` `{path}` | U | 5 s | `{root, branch, detached, upstream?, ahead, behind, state?: merging\|rebasing\|cherry-picking\|reverting\|bisecting, rows:[{path, from?, index, work}], ignored:[path], more: bool}` or `{root: null, why: none\|no_git\|not_yours\|failed}` (section 23.3) |
| `terms` | U | 2 s | `{rows:[{id, title, root, folder, command, created, dead, status, viewers}]}` (`folder`: where it is now, `command`: what runs in front) |
| `monitors` | U | on change | `{rows:[{id, name, x, y, w, h, primary}]}` |
| `devices` | U | 5 s | the paired phones and browsers: the answer of `admin devices` (section 8), each row with `this: bool` added |
| `jobs` | U | on change | `{rows:[job]}` |

### 10.5 Settings rows

`settings.list {panel}` → `[{id, label, kind: toggle|choice|slider|number|text|list|action|info, value, options?: [{v, label}], min?, max?,
step?, unit?, hint?, rev?, tap?, absent?: reason, act?: {id, arg, args?}}]`. Rows are data in `vpc/agent/areas/settings_rows.py`; `settings.set`
accepts only an id in that list and a value of its kind. Backends: `g` = gsettings `schema:key` through the gi helper (look up schema and key
first; an unknown one aborts GLib, so never `Gio.Settings.new`), others as named. Where the table names an action of 10.3, the row carries it as
`act` and the app runs that action with the new value as `arg` instead of `settings.set`, so that its level and its question hold: `autologin`
is `{"id": "sys.autologin", "arg": "on"}`, `rdp` is `{"id": "sys.sharing", "arg": "on", "args": {"service": "rdp"}}`. `M`/`G`: only mercy or only
girni has this today, because of its GNOME version, its session or `shared`; the row looks whether its schema, key or program is there. A row the PC
cannot act on comes with `absent`. The app draws rows with `SettingRows` (section 17): `power` on the page Power, `users` on Users, the clock rows of
`region` on Date and time, every other panel on the page of its name.

Schema short names: `di` org.gnome.desktop.interface, `ds` …desktop.session, `sv` …desktop.screensaver, `pr` …desktop.privacy, `nt`
…desktop.notifications, `wm` …desktop.wm.preferences, `in` …desktop.input-sources, `kb`/`ms` …desktop.peripherals.keyboard/mouse,
`ax` …desktop.a11y (`axa` .applications, `axi` .interface, `axk` .keyboard, `axm` .mouse, `axz` .magnifier), `bg` …desktop.background,
`mu` org.gnome.mutter, `pw`/`co`/`mk` org.gnome.settings-daemon.plugins.power/color/media-keys, `dk`/`dg`/`ta`
org.gnome.shell.extensions.dash-to-dock/ding/tiling-assistant, `sp` org.gnome.desktop.search-providers, `mh` …desktop.media-handling.

| panel | rows: id = backend (kind, values; flags) |
|---|---|
| `displays` | `night.on`=g co:night-light-enabled; `night.auto`=g co:night-light-schedule-automatic; `night.from`, `night.to`=g co:night-light-schedule-from/to (number, hours 0-24); `night.warmth`=g co:night-light-temperature (slider 1700-4700 K); `night.pause`=Color service `DisabledUntilTomorrow`; `frac` (G)=g mu:experimental-features add/remove `x11-randr-fractional-scaling` (rev); `xwayland.scale` (M)=g org.gnome.mutter.wayland:xwayland-scaling-factor (toggle 0.0/1.0); brightness: info "needs ddcutil, not installed" |
| `color` | devices and profiles from `colormgr get-devices` (choice → `color.set`); calibrate and import: info "use the live screen" |
| `power` | `power.mode` = `power.profile`; `dim`=g pw:idle-dim; `blank`=g ds:idle-delay (choice 0/60/120/180/240/300/600/900 s); `suspend.ac`=g pw:sleep-inactive-ac-type (M absent: suspend masked; G absent: "girni must stay on"); `button`=g pw:power-button-action (choice nothing/interactive; tap) |
| `multitasking` | `hotcorner`=g di:enable-hot-corners; `edges`=g mu:edge-tiling; `restore` (M)=g ds:save-restore; `ws.dynamic`=g mu:dynamic-workspaces; `ws.count`=g wm:num-workspaces (1-36); `ws.primary`=g mu:workspaces-only-on-primary; `switch.ws`=g org.gnome.shell.app-switcher:current-workspace-only and dk:isolate-workspaces; `switch.monitor`=g dk:isolate-monitors |
| `appearance` | `style`=g di:color-scheme (default/prefer-dark) and gtk-theme Yaru/Yaru-dark; `accent` (M)=g di:accent-color plus Yaru variant of gtk-theme and icon-theme; `accent.g` (G)=g di:gtk-theme and icon-theme; `wallpaper`=g bg:picture-uri and picture-uri-dark (choice of files in `~/.local/share/backgrounds` and `/usr/share/backgrounds`); `wallpaper.mode`=g bg:picture-options |
| `dock` | `icons`=gnome-extensions enable/disable ding@rastersoft.com; `dg.size`, `dg.corner`, `dg.home`=g dg:icon-size, start-corner, show-home; `dock`=extension ubuntu-dock@ubuntu.com (tap); `dock.autohide`=g dk:dock-fixed (false hides); `dock.panel`=g dk:extend-height; `dock.size`=g dk:dash-max-icon-size; `dock.screens`=g dk:multi-monitor / preferred-monitor-by-connector; `dock.side`=g dk:dock-position (LEFT/BOTTOM/RIGHT); `dock.mounts`, `dock.mounted`, `dock.network`, `dock.trash`=g dk:show-mounts, show-mounts-only-mounted, show-mounts-network, show-trash; `tiling` (M)=extension tiling-assistant@ubuntu.com; `tiling.popup`, `tiling.groups`=g ta:enable-tiling-popup, disable-tile-groups; `pinned`=g org.gnome.shell:favorite-apps (list of app ids) |
| `notifications` | `dnd`=g nt:show-banners (inverted); `lockscreen`=g nt:show-in-lock-screen; `sounds`=g org.gnome.desktop.sound:event-sounds; per app (from nt:application-children) `app.<child>.enable|sound|banners|expand|lock|details`=g nt.application:/org/gnome/desktop/notifications/application/<child>/ enable, enable-sound-alerts, show-banners, force-expanded, show-in-lock-screen, details-in-lock-screen; `forward` (M)=`notify.forward` |
| `search` | `search.apps`=g sp:disable-external (inverted); `search.disabled`, `search.order`=g sp:disabled, sort-order (list); `search.folders`=g org.freedesktop.Tracker3.Miner.Files:index-recursive-directories (list) |
| `mouse` | `left`=g ms:left-handed (tap); `speed`=g ms:speed (slider -1..1); `accel`=g ms:accel-profile (default/flat/adaptive); `natural`=g ms:natural-scroll; `double`=g ms:double-click (ms); touchpad: info "no touchpad" |
| `keyboard` | `sources`=g in:sources (list of `xkb` codes from `/usr/share/X11/xkb/rules/evdev.xml`; tap); `per_window`=g in:per-window; `xkb`=g in:xkb-options (list); `login_layout`: info; `overview_key`=g mu:overlay-key; `shortcuts.<schema>.<key>` for every key of wm.keybindings, shell.keybindings, mutter(.wayland).keybindings and mk (list of accelerators; tap; `settings.reset`); `custom`=g mk:custom-keybindings with name, command, binding (tap); `numlock`=g kb:numlock-state; `repeat`, `interval`, `delay`=g kb:repeat, repeat-interval, delay |
| `accessibility` | `a.menu`=g ax:always-show-universal-access-status; `a.reader`=g axa:screen-reader-enabled; `a.contrast`=g axi:high-contrast; `a.shapes` (M)=g axi:show-status-shapes; `a.motion`=g di:enable-animations; `a.text`=g di:text-scaling-factor (0.5-3.0; rev); `a.cursor`=g di:cursor-size (24/32/48/64/96); `a.soundkeys`=g axk:togglekeys-enable; `a.scrollbars`=g di:overlay-scrolling (inverted); `a.loud`=g org.gnome.desktop.sound:allow-volume-above-100-percent; `a.bell`, `a.bell_type`=g wm:visual-bell, visual-bell-type; `a.osk`=g axa:screen-keyboard-enabled; `a.keys_enable`=g axk:enable; `a.blink`, `a.blink_time`=g di:cursor-blink, cursor-blink-time; `a.sticky*`=g axk:stickykeys-enable, -two-key-off, -modifier-beep (tap); `a.slow*`=g axk:slowkeys-enable, -delay, -beep-press, -beep-accept, -beep-reject (tap); `a.bounce*`=g axk:bouncekeys-enable, -delay, -beep-reject (tap); `a.mousekeys`=g axk:mousekeys-enable; `a.locate`=g di:locate-pointer; `a.hover_focus`=g wm:focus-mode (click/sloppy); `a.secondary`=g axm:secondary-click-enabled and -time; `a.dwell`=g axm:dwell-click-enabled, dwell-time, dwell-threshold (rev); `a.zoom`, `a.zoom_factor`=g axa:screen-magnifier-enabled, axz:mag-factor (rev); `a.lens.*`=g axz:screen-position, lens-mode, mouse-tracking, focus-tracking, scroll-at-edges; `a.cross.*`=g axz:show-cross-hairs, cross-hairs-clip, -thickness, -length, -color, -opacity; `a.filter.*`=g axz:invert-lightness, brightness-red/green/blue, contrast-red/green/blue, color-saturation |
| `privacy` | `lock`=g sv:lock-enabled (tap); `lock_delay`=g sv:lock-delay; `lock_suspend`=g sv:ubuntu-lock-on-suspend; `location`=g org.gnome.system.location:enabled (tap); `camera`, `mic`=g pr:disable-camera, disable-microphone (tap; hint "binds only apps that ask the portal"); `history`, `history_days`=g pr:remember-recent-files, recent-files-max-age; `history.clear`=empty `~/.local/share/recently-used.xbel` (tap); `auto_trash`, `auto_temp`, `age`=g pr:remove-old-trash-files, remove-old-temp-files, old-files-age (tap); `trash.empty`, `temp.delete`=org.gnome.SettingsDaemon.Housekeeping EmptyTrash, RemoveTempFiles (tap); `report`=`sys.report_problems`; `insights` (M)=`ubuntu-insights consent` (tap); `connectivity`=`sys.connectivity_check`; `screentime.*` (M)=g org.gnome.desktop.screen-time-limits:history-enabled, daily-limit-enabled, daily-limit-seconds, grayscale; `breaks.*` (M)=g org.gnome.desktop.break-reminders:selected-breaks, movement interval-seconds, duration-seconds, play-sound; `security` (M): info from `fwupdmgr security` |
| `sharing` | `name`=`sys.hostname`; `rdp`, `vnc` (G), `rygel`=`sys.sharing`; `rdp.view`=g org.gnome.desktop.remote-desktop.rdp:view-only (tap); `ssh` (M)=`sys.ssh`; `ssh` (G): absent "Only somebody at girni could undo this." |
| `apps` | `default.browser|mail|calendar|music|video|photos`=`apps.default` (choice of installed apps); `autorun`=g mh:autorun-never; `autorun.start|ignore|open`=g mh:autorun-x-content-start-app, -ignore, -open-folder (list) |
| `region` | `formats`=g org.gnome.system.locale:region (choice of `locale -a`) and AccountsService `SetFormatsLocale`; `language`=AccountsService `SetLanguage` (tap, "from the next login"); `clock24`=g di:clock-format and org.gtk.Settings.FileChooser:clock-format; `weekday`, `date`, `seconds`=g di:clock-show-weekday, clock-show-date, clock-show-seconds; `weekstart` (M)=g org.gnome.desktop.calendar:week-start-day; `weeknumbers`=g …desktop.calendar:show-weekdate; `ntp`, `time`, `timezone`, `autotz` (M)=`sys.ntp`, `sys.time`, `sys.timezone`, g org.gnome.desktop.datetime:automatic-timezone; on G these four are absent "A server keeps its time zone" |
| `users` | from `users` topic; `autologin`=`sys.autologin` |
| `about` | info from the `identity` topic, firmware version, GNOME, window system |
| `accounts` | info: online accounts listed (`org.gnome.OnlineAccounts`), "add one on the live screen" |

## 11. Changes with a way back

- A `rev` action answers **before** it applies: `{"change": {"id", "kind": "rev", "seconds": 60, "what", "net": true, "keep_act":
  "change.keep_root"}}`, applies 1 s later, and pushes `change` to every session of that PC, also to each new session right after `ready`:
  `{id, kind: rev|timed|count, what, net, seconds_left, state: applying|pending|kept|reverted|failed|cancelled, msg?, keep_act?, undo_act?}`
  (`pending` = applied, waiting for Keep). One `rev` or `timed` change per PC at a time; a `count` may run beside it.
- **Who may keep.** A change with `net: true` (every `rev` of vpc-root) is kept only from a socket that was opened after it was applied (vpc-root
  compares `opened_at`), because a Keep over the old connection proves nothing; when it turns `pending`, the agent sends `SIGHUP` to the door, so
  that links and sockets are new. Every change of the agent (`rev-a`) has `net: false`, cuts no socket and is kept from any socket of that PC.
- vpc-root guard (`rev`): NetworkManager checkpoint on the touched device only (timeout 90 s backstop) **and** a root timer
  `systemd-run --unit=vpc-undo-<id> --on-active=60 --timer-property=AccuracySec=1s /usr/bin/python3 -I /opt/vpc/vpc/root/undo.py <id>`, which reads
  `/var/lib/vpc/pending-<id>.json` and restores radio, VPN, firewall, hosts and the previous connection. Profile edits stay unsaved
  (`--temporary`) until Keep. At start vpc-root undoes every pending file it finds.
- Agent guard (`rev-a`: Bluetooth, displays, settings rows marked `rev`): the previous value is written to `agent-state.json` first; an asyncio
  timer restores it; at start the agent restores what is pending.
- Services have no guard: a disabled or masked unit would only bite at the next restart, long after a Keep. Therefore those that carry the link
  cannot be stopped from a button at all (10.2).
- `timed`: no Keep. The app counts down and shows "offline on purpose, back in mm:ss".
- `count` (restart, power off): the change carries `undo_act: "power.cancel"` and no `keep_act`, and it is sent to every session and to each new one until
  it runs or is cancelled, so that **Cancel** is there on every device, also after the app was closed. Without a delay vpc-root waits 10 s itself, a
  longer one is `shutdown -r|-h +N`. While vpc-root knows of none, it looks at logind's `ScheduledShutdown` whenever a session starts; so one is still
  shown after vpc-root was started again, and one that somebody planned at the PC is shown too.

## 12. Jobs

`{"id": "j…", "title", "kind", "state": "running|done|failed|cancelled", "progress": 0..1|null, "line": "last output line", "rows": [..]?,
"started", "root": bool}`. `kind` is the id of the action that started it (`pkg.apt.upgrade`, `rfiles.search`), so a page finds its running job in
the topic `jobs` also after it was opened again; a job it has just started it finds by the `job` of the answer. At most 1,000 rows, then the job ends
with the line "More than 1,000". Jobs survive a closed app; root jobs run as transient units `vpc-job-<id>` and survive a restart of either service.

## 13. Terminal stream `wss://<host>/ws/term`

First message `{"ticket": "…"}` (from `term.attach` or `term.root.attach`; single use, 30 s), answer `{"t":"ok","id","title","root"}`.
Binary frames: output (PC → app) and key bytes (app → PC, at most 64 KiB each). Text:

| Direction | Message |
|---|---|
| → PC | `{"t":"resize","cols","rows"}` (10..500 by 5..300, debounced 150 ms) |
| → PC | `{"t":"ack","n": <bytes the app has drawn in total>}` every 16 KiB |
| → app | `{"t":"state","alternate_on","mouse","command","folder","dead","status"}` on change, at most once a second |
| → app | `{"t":"exit","status"}` or `{"t":"error","code","msg"}` |

The PC gathers output for 10 ms (at most 64 KiB a frame), stops reading above 128 KiB unacknowledged and reads again below 32 KiB.

## 14. Screen

### 14.1 Stream `wss://<host>/ws/screen`

First message `{"ticket"}` (from `screen.open`), then the agent starts one `vpc-screen` child for that monitor and passes frames both ways.
Binary media header, little endian, 12 bytes: `u8 kind (1 video, 2 audio), u8 flags (bit 0 key frame), u16 0, u32 seq, u32 ms`, then the
payload: one H.264 Annex B access unit, one VP8 frame, one JPEG, or one Opus packet (20 ms).

| Direction | Messages (JSON text) |
|---|---|
| PC → app | `video {codec, w, h, monitor, cursor: "client"\|"frame"}`; `pointer {x, y}` (0..1, when someone else moves it); `cursor {png, hx, hy}` (b64u PNG, when the shape changes); `presence {local_input, idle_s, locked}`; `control {granted, reason: null\|"view_only"\|"local_user"\|"face_guard"}`; `clip {text}`; `rtc {…}`; `path {via: "direct"\|"relay"}`; `error {code, msg}`; `closed {reason: "locked"\|"monitor_gone"\|"logout"\|"stopped"}` |
| app → PC | `ack {seq}`; `keyframe`; `rate {maxw, fps, kbit}`; `pause`; `resume`; `mv {x, y}` (0..1 of the monitor); `btn {b, down}` (browser numbering 0 left, 1 middle, 2 right, 3 back, 4 forward); `wheel {dx, dy, unit: "px"\|"line"\|"page"}`; `key {code, down}` (`KeyboardEvent.code`); `tap {code, mods?: [code]}`; `text {s}`; `paste {s}`; `copy`; `release`; `take_control`; `give_control`; `audio {on}`; `ping` (every 500 ms while something is held); `rtc {…}` |

Each message is `{"t": "<name>", …fields}`.

### 14.2 Rules

- Codec: the app decodes one built-in key frame of each codec (`avc1.42C028`, `avc1.640028`, `vp8`, `jpeg`) and sends the working ones in
  `codecs`; the PC takes the first it can make: mercy `vah264enc` (constrained baseline), `vp8enc`, `jpegenc`; girni `nvh264enc` with
  `h264parse config-interval=-1`, `x264enc`, `vp8enc`, `jpegenc`. The codec string comes from the SPS. Never B-frames. A key frame is an
  access unit that holds NAL type 5.
- Flow: the PC keeps at most `clamp(ceil(rtt*fps)+1, 2, 16)` frames unacknowledged (through the server the round trip is about 0.36 s, which takes 12
  frames at 30 fps); above that it drops **raw** frames before the encoder (never an encoded delta frame). Ack delay above its minimum + 150 ms:
  bitrate × 0.7 (floor 300 kbit/s); below minimum + 50 ms for 3 s: × 1.15 up to the requested value.
- Sizes: phone 1280 wide, 30 fps, 1500 kbit/s; computer 1920, 30, 4000; "all monitors" 640, 10, 500 each. A still screen sends almost
  nothing: no data does not mean disconnected.
- `pause` (the app is hidden): the child stops capturing and no longer keeps the desktop awake; `resume` starts again with a key frame. For the lock of
  section 7 a paused stream counts as closed.
- Release every held key and button on `release`, `pause`, socket close, `lock_all`, end of the child, and after 2 s without a message while
  something is held. On girni ordinary keys are tapped (press and release) on each `keydown`; only modifiers and mouse buttons are held.
  `Ctrl+Alt+F1…F12` is never sent on girni.
- Text outside US ASCII (and every phone paste) goes through the PC's clipboard and Ctrl+V; that replaces the clipboard.
- `audio: true` (mercy): `pulsesrc device=<default sink>.monitor` with `PULSE_PROP=node.dont-fallback=true node.dont-reconnect=true`, the
  name taken from a fresh sink list and required to end in `.monitor`; `opusenc bitrate=96000 bitrate-type=constrained-vbr dtx=true`,
  packets of kind 2. Never a microphone.

### 14.3 WebRTC (tried first, the socket is the way back)

The app: `new RTCPeerConnection({iceServers: [{urls: "stun:stun.cloudflare.com:3478"}]})`, data channels `video` (ordered, reliable), `ctl`
(reliable), `move` (`ordered: false, maxRetransmits: 0`); it sends `rtc {type: "offer", sdp}`; the PC answers `rtc {type: "answer", sdp}`;
candidates both ways `rtc {mline, candidate}`. When `video` opens within 4 s the PC sends media there in parts of at most 16 KiB, each with
`u32 message, u16 part, u16 parts` (little endian); `ctl` carries the JSON messages both ways, `move` carries `mv`. A closed channel: back to
the socket, `path {via: "relay"}`. A PC without GStreamer's `webrtcbin`, `nicesrc` and the `GstWebRTC` typelib answers
`error {code: "no_rtc"}`. No TURN server.

### 14.4 The child `vpc-screen`

Started by the agent as `/usr/bin/python3 /opt/vpc/vpc/screen/main.py` with `XDG_RUNTIME_DIR`, `DBUS_SESSION_BUS_ADDRESS` and, on girni, `DISPLAY`,
`XAUTHORITY` read from `/proc/<gnome-shell pid>/environ`. stdin: first line the config `{"backend": "mutter"|"x11", "monitor", "codecs", "maxw",
"fps", "kbit", "audio", "view_only", "notice", "hold", "rtc"}`, then one client message per line. `view_only` and `notice` are the switches
`screen_view_first` and `screen_notice` of this PC (`ctx.switches`, section 18). stdout: `[u32 BE length][u8 type][payload]`, type 0 JSON to the app,
1 video, 2 audio (payload = header of 14.1 + data), 3 JSON to the agent. `SIGTERM` or end of stdin: release all, close, exit.

**On the direct path the agent does not see what the app sends**, because `ctl` and `move` end in the child. So the child alone obeys the messages of
14.1, the same way from both paths, and the agent learns the rest from type 3: `{"t":"pause"}`, `{"t":"resume"}`, and `{"t":"audio","on":bool}`
whenever sound starts or stops. The other way, `hold` in the config and later the stdin line `{"t":"hold","on":bool}` say that Face Guard is locked:
while it is on, the child throws away every input of both paths, releases what is held and answers `control` with `face_guard`. Only the agent may
send `hold`; it drops a client message of that name, and the child ignores one from `ctl`.

### 14.5 Additions from the building of the screen (accepted by the lead, 23 December)

- The config of the child has `captured` (true, false or null for unknown: Deskflow has the pointer), and the child reports `{"t":"freed"}` when it has taken the pointer back. Super+Shift+Escape goes out only when
  `captured` is not false, because otherwise the Escape would reach the program in front.
- A change of the layout keeps the viewer; the child ends only when its monitor is gone.
- `error {code: "no_sound"}` is new, and `presence.idle_s` is `null` when it is not known.
- `rtc`, `path`, `error` and `closed` always take the socket; `mv` also comes over `ctl` before a click; a change of the path lets go of every key and button.
- `take_control` while somebody sits at the desk is refused once with `local_user`; the second one takes over.

## 15. Files over HTTP

- `PUT /up/<token>` with `X-Offset: <n>`: the body is the file from byte `n`. The PC writes `<dir>/.<name>.<size>-<mtime>.vpc-part` (the name cut so
  that the whole stays within 255 bytes), checks free space first, and renames to `<name>` when `size` bytes are there (never over an existing file
  unless `overwrite`). Size and time say which file a leftover part belongs to: the same file goes on at its length (`offset`), and a part of the same
  name with another size or time is deleted, so that two files are never joined. Answer `{"saved": path}`, or `{"offset": m}` when the body ended early
  (the app calls `files.upload` again and continues). Basename only: empty, `.`, `..`, `/`, NUL and control characters are refused; the folder is
  resolved with `realpath`; the part file is opened `O_EXCL|O_NOFOLLOW` or continued.
- `GET /dl/<token>`: single use, 60 s after issue, `Content-Disposition: attachment; filename*=UTF-8''…`. A folder or several items: a zip
  written straight into the response (`compresslevel=1`, links and special files skipped).

## 16. Notices and audit

The chat gets a message only for what he has to know or answer. Everything else (a screen, a root terminal or the camera opened, the result of an
action, a start) stands in the audit log, which the app shows under Activity; who is connected now stands in `status`. vpc-root sends the messages
with its own copy of the bot token (`sendMessage`, `parse_mode HTML`, `protect_content`, names escaped), with the buttons **OK** (`callback_data "k"`,
which the chat panel dismisses) and **Lock everything** (`vpc:lock:<tag>`, `tag` = `views.tag(pc)`).

| Event | Sound | Text (first line bold PC name) |
|---|---|---|
| `paired` | yes | "New device: {label} ({platform}) can now control {pc}." |
| `web_ask` | yes, at most 3 a day | "A browser wants to control {pc}: {browser} on {os}, {same or not the same} network as your phone, {HH:MM}." Buttons **Check** (`web_app` → `https://<host>/tg/?pc={pc}&view=approve`, `<host>` = the page on which that browser asks, because that one is up) and **Not me** (`vpc:deny:<tag>:<req>`). One message, edited |
| `web_added` | yes | "{label} is connected." + **Remove** (`vpc:remove:<tag>:<device>`) |
| `signed_in` | yes | "{Chrome on Windows} signed in at {pc} with your password. It can look, not control." (with `web_control` `pin`: "It can look, and control with the PIN.") + **Not me** (`vpc:notme:<tag>:<device>`); only for a browser that was not signed in before |
| `guessing` | yes, once a day | "Somebody is trying passwords at {host}: {n} wrong ones within an hour. Nobody got in." |
| `lockout` | yes | "5 wrong PINs from {label}; it waits 15 minutes." / "… removed after 10." |
| `reverted` | no | "{what} on {pc} went back after 60 s."; with `detail.code` `failed`: "{what} on {pc} could not be put back. Look at it." |
| `code_changed` | yes | "The code of Docketrun Assist on {pc} changed." (hash over `/opt/vpc` differs from the last start) |
| `forward` | no | mercy's notifications when `notify.forward` is on (at most 20 an hour) |

**With notifications on a phone** (section 19) the chat keeps every message and its buttons, but a message that a phone has taken comes without a sound, so
that nothing rings twice. A forwarded notification that a phone took is left out of the chat. When no phone takes it, all is as in the table.

Audit line: `{"seq", "ts", "pc", "device", "ev", "detail", "prev"}` where `prev` is the SHA-256 of the line before and `seq` goes on over the months;
also written to the journal. Events: `start, auth, auth_fail, login, login_fail, unlock, unlock_fail, lock, lock_all, pair, web_ask, web_approve, web_deny, remove, act,
act_fail, use, screen_open, screen_close, listen, camera, change_kept, change_reverted, off, on`.

- **Every action that changes a PC leaves a line.** vpc-root writes `act` or `act_fail` for each `by: R` action and for each `D` action, allowed or
  refused; for a `D` action that the agent runs (desktop or Face Guard unlocked, log-out, desktop sharing) `act` means allowed and handed over. The agent
  core writes `use` for each other `by: A` action when it has answered without an error (an upload: when the file is saved), and for the lock that it
  sets by itself (section 7), and `change_kept` or `change_reverted` for a change of its own.
- **`log: false`**, no line:
  - what only looks: `vpc.login.get`, `push.get`, `claude.projects`, `.project`, `.account`, `github.result`, `files.room`, `vpc.audit`, `pkg.simulate`, `power.impact`, `net.public_ip`, `net.ping`, `net.history`, `net.ports`, `net.firewall.status`,
    `net.wifi.scan`, `speed.history`, `settings.list`, `settings.index`, `apps.icons`, `apps.permissions`, `clip.get`, `code.open`, `.names`, `.search`, `.diff`, `files.places`, `.list`, `.stat`, `.read`,
    `.preview`, `.trash_list`, `.search`, `.du`, `rfiles.list`, `.stat`, `.search`, `.du`, `term.folders`, `.attach`, `.history`, `term.root.attach`,
    `.history`, `chat.files`;
  - what he does many times a minute: `vpc.prefs.set`, `bt.scan`, `bt.answer`, `sound.volume`, `.mute`, `.balance`, `.test`, `media.do`,
    `windows.activate`, `.minimize`, `clip.set`, `term.paste`;
  - what has an event of its own: `change.keep`, `.undo`, `change.keep_root`, `.undo_root`, `screen.open`, `cam.snapshot`.
- `listen`: the screen area, when sound is switched on.
- `detail` is a flat object of short texts and numbers; for `act`, `act_fail` and `use` it is `{act, args, code?}`. Never a PIN, password, token, key
  stroke, file content or clipboard text: `args` go in without `secret` and without every argument named `text`, masked like command lines (security.md
  4, rule 7), a longer text cut at 200 characters and a list at 5 entries.
- `vpc.audit` answers these lines without `pc` and `prev`, with the device's present `label` added. The app shows the registry's title and the
  arguments for the three `act` kinds, and a word of its own for every other event.

## 17. Inside the web app: what areas get from the core

`vpc/web/src/core/index.ts` exports (the area packages code against exactly these):

```ts
export type PcName = string;                                   // from `pcs` in config.json
export type Pc = { name: PcName; host: string; system: 'linux'|'windows'; shared: boolean; letter: string; shape: 'circle'|'square'; place: string };
export function usePc(): Pc;                                   // the PC of the screen
export function usePcs(): Pc[];
export type Session = { state: 'connecting'|'offline'|'unpaired'|'locked'|'ready'; unlocked: boolean;
  caps: Record<string, boolean | string | string[]>; switches: Record<string, unknown>; actions: Map<string, ActionMeta>;
  outdated?: 'app'|'pc' };                                      // only while `offline`: the page and this PC do not fit (20.4)
export function useSession(pc?: PcName): Session;
export function useTopic<T>(topic: string, args?: object, opts?: { pc?: PcName; pause?: boolean }):
  { data: T | null; error: VpcError | null; stale: boolean };     // subscribes while mounted and visible
export function useAct(pc?: PcName): (id: string, args?: object,
  opts?: { vars?: Record<string, string>; secret?: object; quiet?: boolean }) => Promise<any>;
  // asks as `ask` and `ask_if` say (popup, hold sheet, PIN sheet), fills arguments and vars into the texts, signs R and D actions,
  // shows the change bar and the after text, throws VpcError; on need_danger it offers extra.act with extra.args and extra.why;
  // resolves with the answer, for a job {job}, for a secret answer with what was sealed in `reply` (6.1)
export function ticketSocket(pc: PcName, path: '/ws/term'|'/ws/screen', ticket: string): WebSocket;
export function url(pc: PcName, path: string): string;           // https URL on that PC, for /dl/ and /up/
export function useActivity(): void;                            // report input as "active"
export type Quick = { order: number; Component: React.FC<{ where: 'overview'|'home' }>; needs?: string[]; home?: 'all'|'own'|'shared' };
  // a quick switch: its place in the grid, the caps it needs, on whose Home card it also stands (own: PCs that are not shared)
export type AreaDef = { id: string; tab: 'overview'|'screen'|'terminal'|'files'|'settings'; title: string;   // id: table below
  icon: React.FC; order: number; group?: 'network'|'devices'|'system'|'desktop'; needs?: string[];
  Page: React.FC<{ rest: string[] }>; quick?: Quick[]; search?: { label: string; words: string; path: string[] }[] };
export function QuickGrid(p: { where: 'overview'|'home' }): React.ReactElement;   // the quick switches of all areas for this PC
export function SettingRows(p: { panel: string; ids?: string[] }): React.ReactElement;
  // the rows of a panel of 10.5 (`ids`: only these, in this order), every kind, with absent, rev, tap, act and Reset
export function go(path: string[]): void;                      // in-app navigation, e.g. go(['mercy','settings','wifi'])
export function holdPage(): () => void;                        // while something runs that a reload would break (an upload, unsaved text):
  // no new version is offered, and closing the page asks first. Call the answer when it is over. `ticketSocket` holds by itself until its
  // socket closes, and so does a change that waits for Keep.
// UI kit: Screen, Section, Row, Toggle, Choice, SliderRow, TextRow, Meter, Spark, Tile, Button, HoldButton, Sheet,
// Empty, Loading, ErrorState, Badge, PcBadge, Segmented, SearchField, KeyRow, VirtualList, QrCode, toast()
export function useSystem(pc?: PcName): SystemWords;              // words, keys and paths of this PC's system (section 24)
// Telegram: tg (window.Telegram?.WebApp), inTelegram, isPhone, haptic(kind), useBackButton(fn), useMainButton(cfg),
// formatBytes, formatRate, formatDuration, formatAgo
```

**The pages** (`registry.PAGES`). `AreaDef.id`, the `panel` of every action (10.1) and of every settings row (10.5) is one of these, so search can open
the page of whatever it finds: `[pc, id]` for the four tabs, `[pc, 'settings', id]` for the others. The address `/?pc=<name>&view=<id>` opens the same page
from a button in the chat, a shortcut of the installed app or a notification; `view=approve` is the page that lets a browser in, `view=lock` opens Home with
the question of **Lock everything**, `view=transfers` what went through, `view=share` the question where files go (section 22.2), `view=chat-files` the question of
`vpc.chat.files`. An address only ever opens a page: it never runs an action.

| Where | ids (package) |
|---|---|
| tabs | `overview` (P9), `screen` (P7), `terminal`, `files` (P8) |
| Network | `wifi`, `cable`, `addresses`, `vpn`, `hotspot`, `proxy`, `firewall`, `ports`, `usage`, `speed` (P10) |
| Devices | `bluetooth`, `sound`, `media`, `printers`, `cameras`, `drives` (P10); `displays`, `mouse`, `keyboard` (P11) |
| System | `power`, `processes`, `services`, `containers`, `logs`, `updates`, `users` (P9); `datetime`, `region`, `about` (P11); `claude` (P14) |
| Desktop | `appearance`, `dock`, `multitasking`, `notifications`, `search`, `apps`, `windows`, `clipboard`, `accessibility`, `privacy`, `sharing`, `color`, `accounts`, `guard` (P11) |
| the core itself (P6) | `paired`, `activity`, `app` (the core's actions; opened from Home) |

**A page inside a tab.** An area whose `tab` is one of the four and whose `id` is not the tab's own opens at `[pc, tab, id, …]`, with what follows as `rest`; today `code` (P20, section 23) at
`[pc, 'files', 'code', path, line?, 'root'?]` (`line` may be empty; `'root'` opens the file through `rfiles.*`, at most 256 KiB, marked as root). It is no page of `registry.PAGES`, so nothing outside the app can open it, and search reaches it through `AreaDef.search`.

Each `vpc/web/src/areas/<area>/index.tsx` has `export default AreaDef | AreaDef[]`; the core loads them with
`import.meta.glob('../areas/*/index.tsx', { eager: true })`, so no area edits a shared file. What the PC sends without being asked the core shows
itself: the change bar, jobs, toasts and the sheet for an `ask` (Bluetooth pairing). `vpc/web/src/core/testing.tsx` exports
`renderArea(element, { pc?, system?, pages?, caps?, topics?: Record<string, unknown>, act?: (id, args) => unknown, unlocked? })` for tests.

## 18. Inside the PC programs

**Agent areas** `vpc/agent/areas/<area>.py` (loaded like the actions) define `HANDLERS: dict[str, async (ctx, args) -> data]` for `by: A`
actions, `TOPICS: dict[str, Topic | Stream]`, and `SOCKETS: dict[str, async (ctx, ws, params)]` for `term` and `screen` (served at
`/ws/term`, `/ws/screen` after the ticket). `Topic(every: float | None, read: async (ctx, args) -> data)`, `Stream(run: async (ctx, args,
emit))` with `await emit(data)`; the core takes a topic's level from `registry.TOPICS`. Optional: `CTL: dict[str, async (ctx, args) -> data]` for commands
of the chat's socket (section 9), `async setup(app)`, `async teardown(app)`, and `async
caps(ctx) -> dict`, the part of `caps` (5.1) that this area knows, asked at every `auth`; the core adds `desktop` and `own`. `Topic`, `Stream` and
`VpcError(code, msg, extra=None)` come from `vpc.agent.context`.

`ctx` gives: `pc`, `config`, `switches` (of this PC, from vpc-root's `hello`), `prefs` (dict, saved on change), `sid`, `device`, `door`, `unlocked:
bool`, `env()` (desktop session environment from the user systemd manager, read each call), `run(argv, stdin=None, timeout=20, env=None) -> (rc, out,
err)`, `root.log(ev, detail)`, `root.forward(app, title, body, chat=True)`, `root.notice(kind, text, view="", tag="", silent=False)` (the ops of section
8), `root.read(what)`, `jobs.start(title, coro(job)) -> job` (`job.update(progress=None,
line=None, rows=None)`), `guard(kind, what, seconds, save, apply, restore, keep=None) -> change` (agent `rev-a`; `keep` runs after Keep, as displays
need it), `emit(msg)` to this socket, `ticket(socket, params) -> str` (30 s, once), `transfer.download(name, writer: async (write) -> None, size=None)
-> url` and `transfer.upload(dir, name, size, mtime, overwrite) -> {"url", "offset"}` (section 15, served by the core), `on_lock(callback)` (lock,
lock_all, unlock run out: streams must stop and release), `paused(on: bool)` (the screen area reports with it what its child says about `pause` and
`resume` (14.4), for section 7), `active(kind) -> int` (open `term` sockets, or `screen` sockets that are not paused; a speed test is `busy` while a
screen runs). `local_ctx(config)` gives the same without a browser session, for the chat socket and `vpc/tests/real`.

**What `setup(app)` may use** when an area works without a browser: `app.ctx`, `app.config`, `app.state_dir`, `app.clock`, `app.spawn(coro)`, `app.off`,
`app.jobs.rows()` (every job of section 12, also root's) and `app.topics.read_once(name)`.

**One reading without a subscriber.** The chat's `status` and `local_ctx` call a topic's `read` once, also when nobody has watched it for hours. Its answer
has to be as good as that of a running topic: a figure that is a difference between two samples (CPU, rates) takes them 1 s apart when the last one is
older than 5 s, and never answers 0 or an old average.

**Root verbs** `vpc/root/areas/<area>.py` define `VERBS: dict[str, async (rctx, args, secret) -> data]` for every `by: R` action of the area,
plus where needed `STREAMS: dict[str, async (rctx, args, reader, writer)]` for the ops `term_attach` and `stream` (vpc-root's server checks sid
and token first, then hands the connection over) and `READS: dict[str, async (rctx) -> data]` for the op `read`.
`rctx` gives: `config`, `run(argv, input=None, timeout=60) -> (rc, out, err)` (clean environment), `guard(kind, what, seconds, devices,
prepare, apply, undo: dict) -> change` (`kind` is `rev`, `timed` or `count`), `job(title, argv, env=None, parse=None) -> job` (`parse(line) -> dict |
None`: a dict becomes a row of the job, else the line is its progress text), `notice(…)`, `audit(…)`, `VpcError`. A handler or verb that started a job
answers `{"job": job["id"]}`.
An area may also define `setup(core)`, called once when all parts are there and before the socket opens; when it fails, the journal says so and the rest runs.
`core.on_lock` is a list of functions without arguments; `core.lock_all()` calls each of them, and one that fails stops neither the others nor the lock.
`core.push` is `None` until the area `push` sets it there (section 19.5): `async tell(kind, text, view="", tag="", silent=False) -> bool`, which answers
within 5 s whether a phone has taken it, and `lapse()`, which `core.lock_all()` calls. An area without the package behind it changes nothing for the others.
vpc-root's core checks arguments (`registry.validate`), level, unlock and seal before it calls a verb. The verb asks `protect`, because only it knows
which unit, container, process or package is meant, and raises `need_danger` or `refused`; a `….protected` verb still refuses what is `refuse`. Agent
handlers do the same for `svc.user`, `proc.signal` and `windows.force_quit`.

**Shared by both**, so that no rule exists twice: `vpc/common/files/` does the work of `files.*` and `rfiles.*` (standard library only, blocking, so
callers use a thread; errors are `VpcError`): one function per action of 10.3 except trash and preview, which need the desktop session and stay with
the agent; `search_command(root, q, content)`, `du_command(path)` and `copy_command(items, dest, move, overwrite)`, which return `(argv, parse)` for a
job; for section 15 `Upload(dir, name, size, mtime, overwrite)` with `offset`, `write(data)`, `finish()`, and `zip_to(write, items)`.
`vpc/common/term.tmux.conf` is the one tmux config, `vpc/common/mask.py` the one place that masks command lines and the arguments in the audit log
(security.md 4, rule 7). The bot's `sessions.login_env()`, `projects` and `face_guard.call(method, path)` are imported, not written again.

The terminal bridge `vpc/common/ptybridge.py` (used by the agent's user terminals and vpc-root's root terminals):
`Viewer(argv, env, cols, rows, send: Callable[[bytes], None])` with `write(data)`, `resize(cols, rows)`, `ack(total)`, `close()`; it answers
tmux's terminal queries once and removes them, gathers 10 ms and applies the 128/32 KiB window of section 13.

## 19. Notifications on a device (Web Push)

A browser that he has allowed to notify him gets a message although the app is closed: the PC encrypts it for this browser (RFC 8291), signs it with a key of
its own (RFC 8292, "VAPID") and posts it to the push service of the browser's maker (RFC 8030). No account, no paid service, no library: `cryptography`
3.4.8 and 46 do it (both tried on 23 December against the example of RFC 8291, and one message through Google's service).

**vpc-root sends** (`vpc/root/push/`, `vpc/root/areas/push.py`), because it holds the notices and the devices and speaks to Telegram already. In the agent
the key would be in reach of every program of the user, on girni of every colleague. The agent only watches (19.6). Only the browser door can have a
subscription: Telegram's web views have none.

### 19.1 Kinds

| `kind` | What | First | Chat |
|---|---|---|---|
| `access` | somebody gets in or tries to: `paired`, `web_ask`, `web_added`, `lockout`, `code_changed` and the message about damaged notes (section 16) | on | yes |
| `change` | `reverted`: a change went back, or could not | on | yes |
| `job` | a job (section 12) or a command in a terminal of the app that ran for at least a minute has ended | on | no |
| `disk` | a disk is nearly full | on | no |
| `away` | another PC of the list does not answer, and when it answers again | on | no |
| `forward` | notifications of the desktop; not on a shared PC. They can show private messages on the phone's lock screen, which the switch says | off | `notify.forward` |

"First" is what a device starts with when he switches notifications on. The text is the one of the chat without its first line; the title is the name of the PC.
No text holds a secret: titles of jobs go through `mask.command`, an error line or the arguments of a command are never in it.

### 19.2 Keys and subscriptions

- `/var/lib/vpc/push_key.pem` (root 0600): P-256, made by vpc-root when it is first needed, one per PC, never copied to another PC. When it is lost or
  cannot be read, a new one is made, and every page subscribes anew at its next unlock, because `key` is another one.
- A service worker registration takes one subscription, for one key; a second key is refused with `InvalidStateError` (tried). So the page registers
  `/sw.js` once **for each PC**: scope `/` for the PC that serves the page, scope `/push/<name>/` for every other (an address that only names the
  registration; the door has no such path). The page registers `/` when it starts and the others when he switches that PC on. `sw.js` takes the name of the
  PC from its scope, so girni cannot send in mercy's name. (An iPhone shows the message itself, 19.4; there the title is what the PC wrote.)
- The subscription lies in the entry of the device in `devices.json`: `"push": {"kinds": […], "quiet": "", "sub": {"endpoint", "p256dh", "auth"} | null}`. It
  goes with the entry, whatever removes that: the app, the chat, the PC, ten wrong PINs, 90 days without use, pairing anew. A device of the Telegram
  door and one that is "only for today" get none (`refused`).
- `lock_all`, and with it `off`, sets `sub` to `null` on every device of the PC and keeps `kinds` and `quiet`. After the next unlock the app hands in the
  subscription again by itself. The ordinary lock after 15 minutes changes nothing: a locked phone is just what notifications are for.
- The push service answers 404 or 410: `sub` becomes `null`. The app renews it when it is next opened. There is no message about that in the chat; with no phone
  that takes them, the messages of the chat ring again by themselves.

### 19.3 The actions

`push.get` → `{"key": "<b64u 65: the public key of this PC>", "sub": "<first 16 hex of sha256(endpoint)>" | null, "kinds": ["access", …] | null, "quiet":
"22:30-07:00" | "", "all": [{"kind": "access", "on": true}, …]}`. `kinds` is `null` on a device that never switched notifications on. `all`: the kinds
that this PC has, with "First" of 19.1 (`forward` only where `shared` is false, `away` only when the list has a second PC).

`push.set`: `kinds` (each one of `all`), `quiet` (`HH:MM-HH:MM` in the time zone of the PC, `""` for none; left out: as it was) and, when the browser's
subscription is new or another than `sub`, `secret` in its seal: `{"endpoint", "p256dh": "<b64u 65>", "auth": "<b64u 16>"}`. So the address reaches
neither the agent nor the audit log. Refused with `bad_args`: a `p256dh` that is no point of the curve, another length of `auth`; with `refused`: an address
that 19.4 does not allow ("This browser uses a push service that {pc} does not know.").

`push.off` deletes `push` from the entry. `push.test` sends "This is a test from {pc}." to this device at once, also in quiet hours, and answers when the push
service has: `failed` with "The push service said {status}." when it refused.

### 19.4 One message

The text is JSON in the form that the Push API calls declarative (`"web_push": 8030`). iPhones and iPads from 18.4 show it by themselves, also when the
service worker is gone; everywhere else `sw.js` gets it as the event `push` and shows the same.

```json
{"web_push": 8030, "notification": {"title": "mercy", "body": "Upgrade 12 packages has ended.", "lang": "en",
 "navigate": "https://pc.docketrun.in/?pc=mercy&view=activity", "tag": "mercy:job:j1f0c22aa9b3d", "silent": false, "timestamp": 1766500000000,
 "icon": "/icons/mercy-192.png", "badge": "/icons/badge-96.png",
 "actions": [{"action": "lock", "title": "Lock everything", "navigate": "https://pc.docketrun.in/?view=lock"}]}}
```

- vpc-root builds `navigate` itself from the `origin` of the device, its own name and `view` (section 17); nobody hands it an address.
- `tag` begins with the name of the PC: Chrome replaces a notification by another one with the same tag also across the registrations of one page (seen
  in the trial). `sw.js` puts the name from its scope before it, whatever the message says. Safari ignores `tag`: there the notices stand one below the other.
- `actions` only for `access`, only this one. It opens the question of Lock everything and needs no PIN. Nothing else ever stands on a notification: what
  gives access or changes a PC happens in the app, behind the unlock. iPhones show no buttons; there a tap opens the page.
- `body` at most 500 characters, the whole text at most 3,000 bytes.

**Encryption** (RFC 8291 with RFC 8188, one record): `ua` = `p256dh`, `as` = the public half of a new P-256 key for each message, `salt` = 16 random bytes,

```
ikm   = HKDF-SHA256(ECDH(as, ua), salt = auth, info = "WebPush: info\0" ‖ ua ‖ as, 32 bytes)
key   = HKDF-SHA256(ikm, salt, info = "Content-Encoding: aes128gcm\0", 16);   nonce = HKDF-SHA256(ikm, salt, info = "Content-Encoding: nonce\0", 12)
body  = salt ‖ u32 BE 4096 ‖ u8 65 ‖ as ‖ AES-128-GCM(key, nonce, text ‖ 0x02 ‖ zeros)
```
`text ‖ 0x02 ‖ zeros` is filled up to a multiple of 512 bytes, so that the length does not tell the kind. A test checks the function against the example in
appendix A of RFC 8291.

**Request**: `POST <endpoint>` over HTTP/1.1 (all four services answer to that) with `http.client`, TLS checked against the system's certificates, no proxy, no
redirect, at most 1 KiB of the answer read.

| Header | Value |
|---|---|
| `Authorization` | `vapid t=<JWT>, k=<b64u public key>`; JWT ES256 with `{"typ":"JWT","alg":"ES256"}`, `{"aud": "<origin of the endpoint>", "exp": <now + 12 h>, "sub": "<the first of `origins`>"}`, signature raw `r‖s`. One JWT per push service is used for 11 hours (Apple wants no new one within an hour) |
| `Content-Encoding`, `Content-Type` | `aes128gcm`, `application/octet-stream` |
| `TTL` | seconds that the service keeps it for a phone that is off: tag `ask` 300, `forward` 3,600, `away` 21,600, everything else 86,400 |
| `Urgency` | `high`; `forward` and everything silent `normal` |
| `Topic` | first 32 characters of b64u(sha256(`tag`)): a newer message of the same tag takes the place of one that still waits |

**Addresses.** Only `https`, port 443, no user name, no fragment, printable ASCII, at most 2,048 characters, and one of: `fcm.googleapis.com` with a path below
`/fcm/send/` or `/wp/` (Chrome and most browsers built from it); `updates.push.services.mozilla.com` below `/wpush/` (Firefox); a host that ends with
`.push.apple.com` (Safari); a host that ends with `.notify.windows.com` (Edge). Checked in `push.set` and again before every request. vpc-root therefore
cannot be made to call any other address.

**What the push services see**: that this PC (its IP address, the name of the first PC in `sub`) sent something to this browser, when, how urgent, and the
length in steps of 512 bytes. Not the text, not the kind, not the name of the page that opens.

### 19.5 Sending (`core.push`, section 18)

`tell(kind, text, view, tag, silent)` sends to every device whose `kinds` hold `kind` and whose `sub` is there. An empty `tag` becomes one that is used once. In the
quiet hours of a device everything but `access` is `silent` (it lies there in the morning and makes no sound). At most 30 an hour to one device, `access` not
counted; what is above is left out, with a line in the journal.

- **`access` and `change`**: one try, 5 s. The chat message waits for its answer and is sent without a sound when a phone took it: the service said 200, 201 or
  202, the device is a `phone`, and it used the app within the last 14 days (a computer or a phone in a drawer must not silence the chat). Else the chat rings
  as it does without notifications.
- **`forward`**: the same, and a message that any phone took does not go to the chat at all.
- **The others**: sent again after 15 s, 60 s and 300 s when nobody answered or the service said 429 or 5xx (`Retry-After` up to an hour counts instead); a
  newer message of the same `tag` takes the place of one that waits. At most 50 wait; a restart of vpc-root forgets them.
- 404, 410: section 19.2. Another 4xx: not again; the journal gets the status and Apple's `reason`, never the address, the text or a key; after a 403 the JWT is
  made anew.

`web_ask` is pushed when its message in the chat is new, not when that one is only edited, and with a sound only when the chat may ring for it (at most 3 a day).

| Event | `view` | `tag` (without the name of the PC) |
|---|---|---|
| `paired`, `web_added` | `paired` | `paired` |
| `web_ask` | `approve` | `ask` |
| `lockout` | `paired` | `lockout` |
| `code_changed`, damaged notes | `activity` | `code` |
| `reverted` | `activity` | `change` |
| `forward` | `screen` | a new one each time |

### 19.6 The watcher in the agent (`vpc/agent/areas/push.py`)

`setup(app)` starts it. It asks `read push` every 30 s and looks only at what is `wanted`; with nothing wanted, or while the PC is off, it does nothing.
What it has told stands in `watch.json`, so that a restart does not tell it again. Its messages go through the op `notice`.

- **`job`**, every 10 s: a job of `app.jobs.rows()` that was seen running and now is `done` or `failed`, 60 s or more after `started` (cancelled ones not: he did
  that). "{title} has ended." / "{title} has failed." `view` `activity`, `tag` `job:<id>`. And a row of the topic `terms`: `command` was no shell (`bash`, `zsh`,
  `sh`, `fish`, `dash`) for at least 60 s and now is one, or the terminal is `dead`, and `viewers` is 0: "{command} in {title} has ended." `view`
  `terminal`, `tag` `term:<id>`. Only the name of the program, never its arguments.
- **`disk`**, every 5 minutes, from the topic `slow`: a file system of at least 20 GB with less than 5 % or less than 10 GB free. Told
  once, and told again only when more than one and a half times that limit was free in between. "The disk {mount} is nearly full: 9 GB of 466 free."
  `view` `overview`, `tag` `disk:<mount>`.
- **`away`**, every 60 s, for every other PC of `vpc/pcs.json`: TLS to `front.addr` of `agent.json` with that PC's name, `GET /healthz`, 15 s. When it has answered
  once and then not for 5 minutes, and this PC's own name still answers the same way (else the server or the own line is down, and nobody is told):
  "{name} has not answered since {HH:MM}." When it answers again: "{name} answers again.", silent. `view` empty, `tag` `away:<name>`. The certificate is not checked,
  because nothing is sent or believed but "it answers".

The monitor of the desktop's notifications (package P11) runs while `notify.forward` is on or `read push` names `forward`, which it asks every 30 s, and calls
`root.forward(app, title, body, chat=<notify.forward is on>)`.

### 19.7 In the page (`vpc/web/src/core/pwa/`, `vpc/web/public/sw.js`)

- **Switching on** happens at his tap, never by itself: `Notification.requestPermission()`, register the scope of that PC, `pushManager.subscribe(
  {userVisibleOnly: true, applicationServerKey: key})`, `push.set` with the kinds that are on at first, then `push.test` is offered.
- **At every unlock of a PC** the page calls `push.get`. With `kinds` set and the permission still there it takes the browser's subscription
  (`getSubscription()`; subscribed anew when it is gone or its `applicationServerKey` is another than `key`) and sends it with `push.set` when its hash is not `sub`.
  Firefox subscribes only at a tap; when the browser refuses, the page shows "Notifications have to be switched on again".
- **`sw.js`** on `push`: shows the notification, always (Safari ends a subscription that shows nothing), without a sound when a window of the app is visible. On
  `notificationclick` it closes it, looks for an open window of the page (`matchAll({type: 'window', includeUncontrolled: true})`), sends it
  `{t: 'open', to: <navigate of the notification or of the button>}` and focuses it; without one it opens that address. The page goes there with
  `go(firstPath(…))`, without a reload; what runs in an open terminal goes on. A notification without a sound carries `silent: true` and no `vibrate`.
- `push.off` also unsubscribes in the browser.

## 20. The installed app and its versions

### 20.1 Manifest

Made by the build from `vpc/pcs.json`, one for each PC, `dist/manifests/<name>.webmanifest`, and the one of the first PC also as `dist/manifest.webmanifest`,
where the installer puts the one of its own PC. For the first PC (any other: `name` "Docketrun Assist girni", `short_name` "Assist girni", and only its own shortcuts):

```json
{"id": "/", "name": "Docketrun Assist", "short_name": "Assist", "description": "Your PCs: screen, terminal, files and settings.", "lang": "en",
 "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#111317", "theme_color": "#111317", "categories": ["utilities"],
 "launch_handler": {"client_mode": ["focus-existing", "auto"]},
 "share_target": {"action": "/share", "method": "POST", "enctype": "multipart/form-data",
                  "params": {"title": "title", "text": "text", "url": "url", "files": [{"name": "files", "accept": ["*/*"]}]}},
 "icons": [{"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
           {"src": "/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
 "shortcuts": [{"name": "Screen of mercy", "short_name": "Screen", "url": "/?pc=mercy&view=screen", "icons": [{"src": "/icons/screen-192.png", "sizes": "192x192"}]},
               {"name": "Terminal of mercy", "short_name": "Terminal", "url": "/?pc=mercy&view=terminal", "icons": [{"src": "/icons/terminal-192.png", "sizes": "192x192"}]},
               {"name": "girni", "url": "/?pc=girni", "icons": [{"src": "/icons/girni-192.png", "sizes": "192x192"}]},
               {"name": "mercy", "url": "/?pc=mercy", "icons": [{"src": "/icons/mercy-192.png", "sizes": "192x192"}]}],
 "screenshots": [{"src": "/icons/shots/phone-home.png", "sizes": "780x1688", "type": "image/png", "form_factor": "narrow", "label": "Both PCs"},
                 {"src": "/icons/shots/phone-terminal.png", "sizes": "780x1688", "type": "image/png", "form_factor": "narrow", "label": "A terminal"},
                 {"src": "/icons/shots/wide-home.png", "sizes": "1440x900", "type": "image/png", "form_factor": "wide", "label": "On a computer"}]}
```

`icon.svg`, `icon-192.png`, `icon-512.png`, `maskable-512.png`, `apple-180.png` (the two marks, drawn as SVG and rendered by the build) and `badge-96.png` come
from P6, the other pictures from P13. Chrome on Android shows only the first three shortcuts, so the first PC, whose page opens anyway, comes last. The pictures are public and are taken from the
app with made-up figures, never from his real desktop.

### 20.2 Service worker

`sw.js` never holds a page or a script of the app: those always come from the PC, so nobody is kept on an old version. It is registered in the browser door only,
with `updateViaCache: 'none'`, and takes over at once (`skipWaiting`, `clients.claim`). Its handler of `fetch` stands only in the registration with scope `/` and
answers only a navigation to `/`, from the network within 8 s, else with `offline.html`, and the icons of that page, from the network, else from its cache.
Everything else goes past it untouched, and an error inside it means the network, never an empty page. `offline.html` is a page without any script; the worker fills it when it is installed with the names and addresses of
`config.json`, gives it a CSP of its own that allows no script and keeps it with its icons in the cache `app-1`, in two forms: "no network" (`navigator.onLine` is
false) and "{pc} does not answer". It loads itself anew every 10 s (`<meta http-equiv="refresh" content="10">`, without an address, so that the page he wanted
comes). When the page of the app sees another `build`, it tells the worker to fill it again (`{t: 'renew'}`).

**Shared from another app** (Android and computers with Chrome or Edge; iPhones have no such thing for web apps): the system posts to `/share`. The same `fetch`
handler takes the `POST` to `/share` (`request.mode` `navigate`), puts each file with its name, type and
time into the IndexedDB database `vpc-share`, store `files` (`{id, at, name, type, file}`; a shared text or link without a file becomes `Shared text.txt`), and
answers with `303` to `/?view=share`. Any page on the internet could post there as well, therefore it only ever leads to a question that names the files: nothing is sent before he
has chosen where to. At most 200 files; what lies there for a day is deleted. The door has no `/share`: without the worker the
system shows its page "not found", and nothing is lost.

### 20.3 Versions

- `vpc/changes.json`: `[{"build": "2026-12-24.1", "what": ["…", …]}]`, newest first, one to five plain sentences about what he will notice. The installer takes
  `build` from the first entry and refuses to install other files under a build that is installed already.
- The page looks at `/config.json` (`no-store`) after every new connection, when it comes back to the front (at most once a minute) and every 10 minutes while it is
  visible. Another `build` than its own is a new version. The same in Telegram.
- It never reloads by itself. The dialog, its words and when it stays away: ui-shell.md 10.3.

### 20.4 When page and PC do not fit

`hello.v` is another number than the page knows: it sends nothing to this PC, `Session.state` is `offline` and `Session.outdated` says who is behind: `'app'` (the PC
speaks a higher number) or `'pc'` (a lower one). Each PC's own page always fits that PC, because both are installed together; so there is always a way in (ui-shell.md
10.4).

## 21. Claude and GitHub: the bot's own functions, once

Projects, chats, sessions and the two logins are done by the bot's modules (`agent.py` with its `OPS`, `sessions.py`, `history.py`, `projects.py`, `account.py`,
`github.py`), for the chat and for the app. Nothing of them is written again.

**The way.** mercy's bot runs an action on girni as a program: `python agent.py`, one JSON request on stdin, one JSON answer as the last line, only the functions of
`OPS`. The app uses the same door on its own PC: `vpc/agent/claude/bot.py`, `async call(op, **args)`, starts
`<python of the agent> -E -s -B /opt/vpc/agent.py` (from a source tree the one in the repository) with a clean environment (`HOME USER LOGNAME SHELL LANG PATH
XDG_RUNTIME_DIR`, and from `agent.json`: `PROJECTS_ROOT` = `projects_roots` joined by `:`, `CLAUDE_CMD`, `GITHUB_SCOPES`), writes `{"op", "args"}` and reads
`{"ok"}` or `{"error"}`. One call takes 0.05 s (measured), so topics may use it too.

- **`/opt/vpc` holds root-owned copies** of these modules, laid there by the installer like the three before. So the app runs no code from the bot's folder, and
  a change there reaches the app only with the next `install.sh`. The bot needs nothing of the app, the app nothing of the bot's service: each works while the other is off.
- **Both see the same sessions**, because these live in the tmux server `claude-rc`, whoever started them. Two that start the same project at once get one session
  (`sessions.start` sees to it); a login that is begun in one place ends an unfinished one of the other, which then hears `gone`.
- **A session must not end with vpc-agent.** The first session starts the tmux server, and that one stays in the cgroup of who started it. So `open_chat`, `login` and
  `github_login` run behind `systemd-run --user --scope --collect --quiet [-p OOMPolicy=continue, from systemd 253] --`; all others run directly.
- **At a shutdown** the bot's service stops every session cleanly before the user's services end: the installer gives it `After=user@<uid>.service` (a drop-in,
  install.md 1), because systemd stops in the reverse order.
- For tests `sessions.SOCKET` is `CLAUDE_RC_SOCKET` of the environment, else `claude-rc` (P8, who owns `sessions.py` in that wave); `call` hands it on when `VPC_TEST` is set.

| Here | `OPS` |
|---|---|
| `claude.projects` | `projects` |
| `claude.project` | `folder(name)`, then `chats(path)`, and `session` when it runs |
| `claude.open` | `folder(name)`, for `chat` only an id that `chats(path)` lists, then `open_chat(path, chat)`, at most 60 s; a second tap on the same project gets the job that runs |
| `claude.stop`, `.clear`, `.stop_older` | `session(key)`, `stop([name])`, at most 120 s; `stop_older(before)` |
| topics `claude`, `claude_session` | `running`; `session(key)`. `key` = `agent.mark(<name of the session>)` |
| `claude.account` | `whoami` and `github` (`account.LOGGED_OUT` becomes null) |
| `claude.login`, `.login_code` | `login(email)`: without a `url` the answer is `failed` with `extra.screen`; `login_code(code)`, whose argument is called `text` here so that the code never reaches the audit log. `account.EMAIL_RE` and `CODE_RE` are checked first |
| `github.login`, `github.result` | `github_login`, with `url` `https://github.com/login/device`; `github_result(code)`, which waits up to 25 s, so the page asks again until 15 minutes are over |

The app never sends a path, only the name of a project, and the PC looks it up. `tail` is text of a terminal: shown as text, never written into a log.

**Levels.** Everything here needs the unlock, like a terminal of the user, which can do the same and more: a session runs with `bypassPermissions`. When he decides
to put the logins behind the PIN (SPEC.md decision 14), `claude.login`, `claude.login_code` and `github.login` get the level `D` in the registry and nothing else changes.

**As a terminal.** `term.attach`, `term.history` and `term.paste` take `c<key>` for a session of Claude (own terminals are `t<8 hex>`). It shows Claude's own screen, for a
resumed chat the whole conversation. P8 does it with a second target of the same viewer: server `-L claude-rc`, session options `status off`, `prefix None`,
`prefix2 None`, `mouse off`, and `window-size latest` while somebody looks; when the last viewer of the app has gone, `resize-window -x 220 -y 50`, because the bot
reads the link of a session from a screen that wide. `term.close` and `term.rename` refuse it: "Stop it on the page Claude."

**Additions from the building of P14 (23 December).** `claude.project` also answers `folder`. A row of `claude.open` carries `name` and `chat`, one of `claude.stop` is `{key}`. A start after which Claude has ended
is a failed job. The code of a login that was replaced by a newer one is answered with `gone` and never typed: the part behind `#` in the code is the `state` of its link. `account.submit` of the bot checks the same.

## 22. Files in both directions

### 22.1 What went through (`transfers`)

The agent core notes every upload and download of section 15 and the file jobs of 22.4 and 22.5: the topic `transfers`. While it runs, `done` moves at most once a second. The
last 200 stay in `transfers.json`: names, folders, sizes, times and how it ended, never a content; no line in it is ever a link that still works. `id` of an upload is the first
12 hex characters of sha256(`lp(folder, name, size, mtime)`), so one that goes on is the same row; a download gets a new one each time. An upload whose body has ended early is
`waiting` for a day, then its part file is deleted and it is `cancelled`. `transfers.cancel` cuts a running one and deletes the part file. A download that the
browser took over ends with `done` when the last byte has left the PC; whether the phone has kept it, only the phone knows.

### 22.2 The queue in the page

One queue for the whole app, in `vpc/web/src/areas/files/transfers/`. It outlives a change of the page, not a reload.

- Two at once for each PC, the others wait in their order. An upload goes in one body from `offset` to the end (`XMLHttpRequest`, because `fetch` tells no progress of a
  body). Pausing cuts it; going on calls `files.upload` again, which says where.
- A lost connection: again after 1 s, doubling to 30 s, at once on `online` and when the page is visible again. An answer `{offset}` is no error.
- While something runs and the page is visible it holds `navigator.wakeLock` (a switch, on), so that the phone does not go to sleep under it. In the background Android
  goes on for some minutes at most and an iPhone for seconds; the row then says "Waits for the app", and it goes on from the same byte when he comes back.
- Before the first byte the page asks `files.room` for the whole queue and says "Not enough room on mercy: 12 GB to send, 9 GB free." Names that are there are asked about once
  for all: **Keep both** (first choice: "name (2)"), Replace, Skip.
- Folders: `webkitdirectory`, or dropped (`webkitGetAsEntry`). First every folder with `files.mkdir` (one that is there is fine), then the files. Paths of the source that hold
  `..` are left out and named.
- Downloads: one file goes to the browser's own download, or in Telegram to `downloadFile`; several items or a folder as one zip, or one after the other. **Share…** fetches up
  to 100 MB into the page and hands them to the system (`navigator.canShare({files})`, `navigator.share`), which on an iPhone is the way into Photos and Files.
- After a reload the page knows from `transfers` what had not come through. A file from the share sheet is still in `vpc-share` and goes on by itself; for others: "Choose
  film.mp4 again and it goes on at 61 %." Size and time have to be the same.

### 22.3 Names and folders

`vpc/common/files` decides about every name, wherever a file comes from (15). `clean_name(name) -> str` makes one that it accepts out of what a stranger's app calls it: the last
part of a path, without control characters and direction marks, dots at the beginning kept only for one of his own choice in the app, at most 200 bytes with the ending kept, and
"file" when nothing is left. `free_name(folder, name) -> str` finds "name (2).ext". Received files get the mode of a new file without the right to be run, and nothing opens them:
no preview is made, no archive is unpacked, no program is started before he taps.

### 22.4 Into a PC through the chat (`chatfiles.py`, a module of the bot, standard library only)

He sends files, photos, videos, voice messages or albums to the bot. The bot keeps their `file_id`s with the panel, asks once where to, and calls on the chosen PC, one file after
another, `OPS["receive"](file, target)`: that PC fetches the file from Telegram with its own copy of the token (`getFile`, then `/file/bot<token>/<path>`; no error text ever
holds the address) and saves it with `Upload`, never over another file.

- `OPS["targets"]() -> [{"key", "label"}]`: always first "From Telegram" (`From Telegram` in his download folder, made when needed), then the folders that he has allowed in
  the app. `chat-folders.json` `{"folders": [path]}` is written by `chat.folder` alone. A folder is allowed in the app because a file in the wrong place can be a program: one in
  `~/.config/autostart` runs at the next login.
- `OPS["receive"]({"file_id", "name", "size", "kind", "at"}, target) -> {"name", "folder", "size"}`. Without a name (photos, voice): "Photo 2026-12-23 08.31.jpg". Refused: a target
  that is not on the list, less than 5 GB left on the disk afterwards ("The disk of mercy is nearly full."), more than 2 GB from the chat within a day.
- **Telegram gives bots files of at most 20 MB.** A larger one is not tried: the panel names it and has the button [Send it with the app] (`/tg/?pc=<name>&view=share`).

### 22.5 Out of a PC through the chat

Two ways, both behind the app, because whoever has only his Telegram must not get at files:

- **Send to chat** in the app (`files.to_chat`, unlocked): the agent runs the program of section 21 with the token from `bot.env` and the op `send_files(paths, chat=None) -> {"sent", "too_large", "failed"}`, which posts
  them as documents to `chat`, else to the first of `ALLOWED_USER_IDS`: up to ten in one message (`sendMediaGroup`), at most 50 MB each and in all for one message. Larger ones and folders are refused before the start,
  named, with "Download it with the app".
- **Files in the chat**, after he has allowed it in the app: `vpc.chat.files` (`D`: PIN, fingerprint or passkey at that moment) lets the chat list and take files of that PC for 5,
  15 or 60 minutes. vpc-root keeps the end in memory (`READS` `chat` → `{until}`), `lock_all` and `off` end it at once (`core.on_lock`). The agent asks vpc-root before every
  single `chat_files`; without it the answer is `{"until": null}`, and the page shows the way into the app.

`chat_files` (section 9): `open` `{id?, page?}` → `{until, label, up: id|null, rows: [{id, name, type: dir|file, size, marked}], pages, marked: {n, bytes}}`, without `id` the places
(Home, Downloads, From Telegram, the project folders); `mark` `{id}` puts a file into the selection or takes it out; `clear`; `send` `{chat}` → `{sent, too_large: [name], failed:
[name]}`. `id` is a random word of 8 characters that stands for a path in the agent's memory while it is allowed, because a button has 64 bytes; it means nothing afterwards. Hidden
files are not listed. Every `send` leaves an audit line `use` with `files.to_chat` and the paths.

**A Bot API server of our own** would take files up to 2,000 MB, and is left out: it is a second service to build from source and keep up on every PC, needs an application id
of his Telegram account, and a bot belongs to one server at a time. girni could take over from a silent mercy only after a log-out there and ten minutes, so the chat would lose
the very thing that keeps it alive. What is larger goes with the app, which has no limit.

### 22.6 Sums, broken downloads, and from one PC to the other (lead, 23 December)

- **`/up/<token>?sum=<hex>`**: SHA-256 over the SHA-256 digests (32 bytes each, in order) of the file's blocks of 4 MiB, because a browser cannot take one SHA-256 over 5 GB without holding
  the file in memory. The PC compares before the file gets its name; a wrong sum answers 422 and leaves nothing behind. Without `sum` it is as in section 15.
- **`/dl/<token>`** stays good until its file is through, for `Range`, at most 15 minutes after the last byte, and is given only to the device that asked for it (the download itself carries no sign of the device). Everything that locks, removes the device
  or turns the app off ends it. A request without the token's own range rules (more than four at once, a second start from 0 after the end) is refused.
- **The idle lock** leaves `/up/` addresses alone that were given out and are not used yet, for at most 12 hours: they only bring in files that he has chosen already. `lock_all`, `off` and the
  removal of the device end them.
- **From one PC to the other**: the page, unlocked on both, asks the target for its `/up/` addresses (one per file, with size, name and folder fixed in the token) and gives them to the source,
  which sends the files itself. The source sends only to `https://<host of another PC in pcs.json>/up/`, checks the certificate, follows no redirect and takes no other address from anybody. No PC
  gets a key, a device or a login of the other. Both write it into their books (who, how many, from where, to where). [Stop] works on either side; what was handed over goes on when the page is
  closed, and `lock_all` on either side ends it. A file that exists on the target is asked about before, as with every upload.
- `AreaDef.Strip?: FC` (section 17): drawn by the shell on every page beside `JobStrip`; one area uses it, the queue.

## 23. The editor and what it knows about a project

Agent area `vpc/agent/areas/code.py` with its modules in `vpc/agent/code/`, everything as the user and only for him: `code.*` with level `U`. Standard library and `git`, when it is there; nothing is installed for it. Blocking work runs in
threads, the search in a process of its own. The page: ui-code.md.

### 23.1 Open and save

- **What opens**: a normal file (a link is followed) of at most 2 MiB (2,097,152 bytes) in UTF-8 without a NUL byte. `text` is exactly what stands in the file, with its line ends and the mark at its beginning; the page keeps both.
  Else `refused` with `extra.reason`: `large` (`extra.size`), `binary`, `permission`, or `not_found`.
- **Project**: the nearest folder above that holds a `.git`, else the entry of the bot's `projects.list_projects()` in which the path lies, else the file's own folder. `name` is the last part of `root`.
- **Save**: `vpc.common.files.change.write(path, text, sha256, limit=2097152)`, the same as `rfiles.write` (compares, writes a file beside it, keeps mode and owner, `fsync`, then takes its place). `sha256` empty: `O_EXCL` in a folder that is there,
  mode 0644 less the umask. The length counts in bytes of UTF-8, and the message stays below the 4 MiB of section 5; the page says so before it sends a longer one.
- **`secret`** decides whether the page may keep a draft (ui-code.md 6). True when one of these holds, for the text that was read or saved:
  - the name: `.env` and `.env.*` (not `.env.example`, `.sample`, `.template`, `.dist`), `.netrc`, `.pgpass`, `.npmrc`, `.pypirc`, `.git-credentials`, `.htpasswd`, `id_*` without `.pub`, or one of the ends `.pem .key .p12 .pfx .jks .keystore .kdbx .ovpn`;
  - the folder: one of `.ssh .gnupg .aws .kube .docker` in the path, or `.config/gh`, `.config/gcloud`;
  - a name for which `mask_words.secret_name` is true, when the end is none of a programming language, a style, a page or a document (`token.txt`, `credentials.json`, but not `token.ts`);
  - the text: `mask.holds_secret(text)` (a private key, a token of Telegram, or a run that the mask knows by its shape);
  - in `.json .yaml .yml .toml .ini .conf .cfg .properties`: a line `name: value` or `name = value` whose name is a `secret_name` and whose value has 6 characters or more and does not begin with `$`, `<`, `/`, `.` or `~`.

  Counted over 27,000 files of his projects on 23 December, the last two mark 81.

### 23.2 Names and search

The list of files is the same for both: in a repository `git ls-files -co --exclude-standard -z`, else a walk that leaves out `.git node_modules .cache .venv __pycache__ dist build .next` and does not follow links. `code.names` answers in 0.2 s for the
largest of his repositories (35,651 files, 1.9 MB); above 50,000 `more` is true.

`code.search` reads these files one after the other in one process with Python's `re`, on every PC the same: no `rg`, no `grep`, no second dialect of expressions, and rows that do not depend on what is installed. Measured on 23 December: 150 MB in 35,651
files in 1.3 s with 115 MB of memory. A file is read up to 2 MiB; with a NUL byte or not in UTF-8 it is passed over. `only` holds patterns for the relative path (`*.ts`, `src/`; one with `!` in front leaves out). `regex` false: the text as it is. `line` from 1;
`col` from 0 and `len` in UTF-16 units, as the page counts; `text` is the line, at most 300 characters around the place, without its end. It ends at 1,000 rows, after 20 s (an expression that never ends) or with `job.cancel`; the last line of the job
says which. A wrong expression is `bad_args` with Python's words.

### 23.3 git, only reading

Every call: `git -C <root> -c core.fsmonitor=false …` with `GIT_OPTIONAL_LOCKS=0`, `GIT_TERMINAL_PROMPT=0` and `LC_ALL=C.UTF-8`, 10 s at most. `GIT_OPTIONAL_LOCKS=0` matters most: without it a look from the phone takes the lock of the index in the
moment in which Claude commits.

**A repository can name programs that git runs, even for a status**: tried on 23 December, `core.fsmonitor` and a `clean` filter in the repository's own `config` both ran at `git status`, `core.fsmonitor` also when a file was read out of the index. A folder that
somebody sent him must not run anything because he looks at it. So first `git config --show-scope --includes --name-only --list -z`; for each `filter.<x>.*` of the scopes `local` and `worktree` the status gets `-c filter.<x>.clean= -c filter.<x>.process=
-c filter.<x>.required=false`. His own filters (`git lfs`, scope `global`) go on working. Differences never come from `git diff`, but from the two texts.

- **Topic `git`**: `status --porcelain=v2 --branch -z --untracked-files=normal --ignored=matching` (0.13 s for the largest repository). `index` and `work` are git's letters, `.` for none, `?` for new, `U` in both for a conflict; `from` when it was renamed; paths
  relative to `root`; at most 2,000 rows, then `more`. `state` from the files in `.git`. `why`: `none` no repository, `no_git` no program, `not_yours` git refuses a folder that belongs to somebody else.
- **`code.diff`**: `new` is the file as it is, `old` that of the last commit (`head`: `cat-file blob HEAD:<path>`, of `from` when it was renamed) or of the index (`index`: `:<path>`). null: not there. Either one binary or above 2 MiB: `refused` with `extra.reason`.

### 23.4 In the page

`vpc/web/src/areas/code/`, an area of its own with `id: 'code'`, `tab: 'files'` and a `Page` that is loaded when it is opened. CodeMirror comes only in there, each language in a file of its own. From P8 it takes `TerminalPane({ pc, id })` of
`areas/terminal/pane.tsx`, from the core `useTopic`, `useAct`, `holdPage`, `useSystem`. Kept on the device, for each PC: `localStorage` `vpc-code:<pc>` (open files with place, edges, sizes of type), and drafts in the IndexedDB `vpc-drafts-<pc>`, store `drafts`, key
`path`, value `{text, sha256, at}`. When a PC no longer knows this device, the core deletes that database together with the device's keys.

## 24. What depends on the system of a PC

His word of 23 December, 09:06: on a Windows PC the terminal is PowerShell, and everything else is Windows' own. That gets a specification of its own. What is settled now, so that no page has to be written again:

- **Which one**: `system` in `pcs.json` (section 2), and so in `config.json`; `pc.system` in `ready` says what the PC itself finds (`sys.platform`), beside `pc.os`, the text to read. Until `ready` the page takes the first, then the second.
- **What it has**: `pages` in `ready`, the ids of `registry.PAGES` that this PC serves; today all of them. **A page that is not in it, a button whose action is not in `actions`, and a row that the PC does not send are absent**, not grey. Grey with the reason stays for
  what this system has and this PC lacks (`needs`).
- **What the PC says itself** needs nothing here: titles, questions and answers of the registry, the rows of the settings, the places of `files.places`, the folders of `term.folders`, the paths.
- **What the page says** comes from one file, `vpc/web/src/core/system.ts`, through `useSystem(pc?)`. An area writes none of these words itself:

```ts
export type SystemWords = {
  system: 'linux'|'windows';
  terminal: string;                    // 'Terminal'            | 'PowerShell'        the tab, its page, every button to it
  asRoot: string;                      // 'As root'             | 'As administrator'
  root: string;                        // 'root'                | 'administrator'     the mark on a terminal, a tab, a file
  superKey: string;                    // 'Super'               | 'Windows'           key rows, shortcuts
  pair: string;                        // 'sudo vpc pair'       | 'vpc pair'          what to type at the PC
  path: {                              // '/home/x/a b'         | 'C:\\Users\\x', '\\\\server\\share\\x'
    isAbsolute(text: string): boolean;
    parts(path: string): { name: string; path: string }[];     // for the line on top of Files, the disk first
    join(folder: string, name: string): string;
    name(path: string): string; folder(path: string): string;
    validName(name: string): boolean;                          // the PC checks again, and its answer counts
  };
};
```

**Proven without a Windows PC**: `renderArea(…, { system: 'windows', pages: […] })`. Every area that uses one of these words has one test with it: PowerShell, "As administrator", "Windows" and `C:\Users\x` stand where they belong, and the text of the
page holds none of "Terminal", "As root" and "Super".

Left for the Windows specification, because it belongs to the program on that PC: the check of paths in the registry and in `vpc/common/files`, its own actions, settings rows and pages, terminals, files as administrator, everything of the installer.

## 25. Signing in on the web with a name and a password

His order of 23 December, 13:59: the address in a browser first asks for name and password, then shows his PCs. It is a third way in beside code (5.2) and number (5.3), which stay for a lost password. Telegram's door does not change. Built by P21.

### 25.1 One account, on one PC that is his alone

**Name and password lie on the login PC and nowhere else**: the PC whose page is opened, today mercy. Every other PC that he lets take part gets a **pass** signed by the login PC, as the Telegram door gets `init_data` signed by Telegram. So:

- girni never sees the password, nor anything made from it, not even a slow hash that somebody with girni's login could work on. **What a stolen file of girni is worth: nothing.** It holds the public key of mercy's login.
- A new password need not reach any other PC, also none that is off: a pass is good for one hour, and only a browser that is still signed in at the login PC gets the next one.
- While the login PC is off, there is no web login. That costs nothing: its page is off with it. girni's own page (`pc-girni.docketrun.in`) has code and number as before and **never a field for the password**, because whoever has girni's login can change that page. For the same reason
  `vpc.login.set` is refused on a shared PC, and a PC takes `login` only from a page of its own address (`origins[0]`).

Compared and left out: a value for each PC, derived in the browser with a slow function, and a protocol in which the password never leaves the browser (OPAQUE). With both girni would hold something on which its graphics card can try passwords, and neither helps against a page that was changed, because it reads the
keyboard. The password goes to vpc-root of the login PC in a seal, so neither the agent nor the server in between sees it.

**Kept on the login PC** in `/var/lib/vpc/login.json` (root 0600): `{"v": 1, "user", "kdf": "scrypt", "n": 131072, "r": 8, "p": 1, "salt", "hash", "since", "round", "hold", "shows": {"<host>": "<root_pub>"}}`; the hash is over `lp(user, password)`, so name and password are checked in one. `login_key.pem` beside
it: ECDSA P-256, made at the first `vpc.login.set`. **On another PC**: `"trusts": {"host", "key"}` in the same file, no more.

**Name**: 3 to 64 of `a-z 0-9 . _ - @`, capitals count as small letters. **Password**: 12 to 128 characters of any kind, blanks too, after NFC; no rule about digits or signs. Refused, with the reason: the name in it as the whole, one character or a straight run repeated, and what stands in
`vpc/common/passwords.gz`: the 31,144 entries of 12 characters or more of SecLists' `Pwdb_top-1000000.txt` (MIT, commit `0aa4d39c`, SHA-256 of the whole file `e9a88f67aafe65496682dc374559ee714e978bee50314767494c3e37a18c9fc8`; 215 KB packed), without regard to capitals.

### 25.2 The login

```
app → {"t":"login","pub":"<b64u 65>","sig":"<b64u>","browser":"chrome|…","os":"windows|…","own":true,"seal":{…}}
      sig  = ECDSA-SHA256(device key, lp("vpc1 login try", host, nonce))
      seal = as in 6.1, with salt = nonce bytes, info = "vpc1 login", aad = lp("vpc1 login", host, pub); plaintext {"user", "password"}
PC  → {"t":"signed_in","device":"…"}          then the app pins root_pub of `hello` and sends `auth` on this socket
   or {"t":"refused","code":"wrong_login","msg":"Name or password is wrong."} + close 4001; the page opens the next socket by itself
```

`pub` in the additional data ties the seal to this browser: nobody in between can hand it in for a key of his own. `browser`, `os`, `own` as in 5.3; `own: false` keeps the key in memory and the entry ends with the session, 4 hours at most.

**The entry** of a device gets two fields. `login`: `{"at", "used", "round"}` or null. `control`: true for whoever came in by code, number or Telegram, false for a browser that only signed in. A login of a browser that is known already renews `login` and leaves everything else, so one that was
confirmed once stays confirmed. When `max_browsers` is reached, the oldest entry with `control: false` goes, so that nobody can fill the list.

**What it opens**: the level `L` on this PC until `look_until`: 30 days without use, 180 days at most (`login_unused_days`, `login_max_days`), or until a new password, "Sign out", "Not me" or `off`. `ready` carries `look_until`; for the app such a session is `ready` with `unlocked: false`, as in Telegram.
Everything above `L` needs the unlock as before.

**Guessing.** A try is counted and on the disk before it is checked, one check runs at a time (never in the way of a PIN check), at most three wait; the hash is always calculated, also for a wrong name, so answer and time are the same.

| Who | Wrong ones |
|---|---|
| one address (IPv6: one /64) | 5 in 10 minutes, 20 a day |
| all that are unknown together | 60 an hour, 300 a day; then only the next row gets in, and he hears of it (`guessing`) |
| a browser that signed in before (its `sig` shows it), or an address from which a paired device came within 30 days | 10 in 10 minutes, 60 a day for each, not touched by the row above |

Over the limit: `busy`, "Too many tries. Wait ten minutes, or take another way in." So a stranger can at most close the password for unknown places while he goes on; from home, from known browsers, by code and by number he still gets in. A right password empties the counters of that browser and that
address.

### 25.3 The other PCs: the pass

```
app → login PC   {"t":"login_pass","id":14,"host":"pc-girni.docketrun.in"}        needs `look_until` or the unlock, and that host among `shows`
login PC         pass = b64u(J) + "." + b64u(ECDSA-SHA256(login key, lp("vpc1 pass", J))),
                 J = {"v":1,"host":"pc-girni.docketrun.in","pub":"<b64u 65>","name":"Chrome on Windows","os":"windows","own":true,"iat":<wall seconds>}
app → girni      {"t":"auth","device","sig","platform","pub":"<b64u 65>","pass":"…"}
```

girni takes it when the signature is that of its `trusts`, `host` is its own, `pub` is the key that signed this `auth`, `origin` is that of the login PC, and `iat` is at most 1 hour old and at most 60 s ahead ("The clocks of the two PCs differ." otherwise). An unknown device gets an entry with `control: false`; an
entry that has `control` keeps it. `look_until` = `iat` + 1 hour: then the agent sends `locked` with the reason `login`, and the app comes back by itself with a new pass, or shows the login when there is none. The app compares girni's `root_pub` with the one that came with the pass, before it sends a PIN there.

**Who lets a PC take part**: he, in the app inside Telegram, where every PC is connected already: `vpc.login.trust` on girni (girni's own PIN or his finger), then `vpc.login.show` on mercy with girni's `root_pub`, which the phone has pinned. No file goes from PC to PC, and it works the same for any further PC. Taking it back
on either side is enough. Such a PC never trusts back: mercy trusts nobody.

### 25.4 The first control from a new browser

A browser that signed in may look. **Before it can control for the first time, it is confirmed on the phone, once**, with the number of 5.3 (`web_begin` with the same device key; `approve` sets `control` and keeps `login`), or with a code of 5.2. Until then `unlock`, `bio_enroll`, `passkey_register` and every `D` answer `need_phone`.

Why not the PIN alone, as was thought first: name, password and PIN are all things that he types. Whoever shows him a page that looks like ours, once, has all three, and then takes a terminal with root from anywhere, at any time, without touching anything that is his. The door as built stands against exactly that
(security.md 2). With the number the thief gets figures and names, and he a message at once.

`vpc.login.control {way: "pin"}` switches it off (`web_control`): then the PIN typed in the new browser gives control at once. For browsers that have never had a right PIN there is then a count of their own: 3 wrong, and that browser is out; 6 a day from all of them, then they hear `need_phone`. The count of
section 7 (20 a day for the PC) does not include them, so somebody with the password cannot switch off his PIN.

### 25.5 Telling him, and throwing out

- Each new browser: the notice `signed_in` at once, on the phone (kind `access`) and in the chat.
- **Not me** (chat; ctl and admin `not_me {device}`): that browser goes, `round` goes up, which signs out every browser that came in with the password, and `hold` is set: the password opens nothing until a new one is set. The message becomes "Signed out. This password lets nobody in any more." with
  [Set a new one] (`web_app`, `view=app`). It only takes access away, so it needs no PIN.
- **A new password** raises `round` too. Browsers with `control` stay connected, but have to unlock before they see anything.
- **Sign out** in a browser: `vpc.devices.remove` for itself on every PC. **Sign out everywhere**: `vpc.devices.remove_browsers` on every PC that answers; one that does not forgets them within the hour.
- `lock_all` leaves `login` alone (it ends control, not looking); `off` and a closed browser door refuse `login` with `door_closed`.
- On the PC: `sudo vpc login` (name and password, typed twice, no echo), `sudo vpc login off`; `vpc status` says whether it is set.
