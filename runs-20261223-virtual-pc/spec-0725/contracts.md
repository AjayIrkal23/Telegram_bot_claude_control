# Contracts of the virtual PC

Everything that two parts share. A worker builds against this file. Nobody changes a name here without changing every user of it.
Part of [SPEC.md](SPEC.md).

## 1. Conventions

- JSON text, UTF-8. `b64u` is base64url without padding.
- `lp(a, b, …)`: each part preceded by its length as 2 bytes big-endian, then concatenated. Text is encoded UTF-8.
- Times are Unix seconds. Sizes are bytes unless said.
- The PCs stand in one list, `vpc/pcs.json` (section 2), today mercy with `pc.docketrun.in` and girni with `pc-girni.docketrun.in`. Code never
  decides by a name: where these files say "mercy only" or "on girni", it asks for the reason, which is a capability (`caps`), the kind of session
  (Wayland, X11) or `shared` (other people use this PC). Names stand only in that list, in the registry (10) and in texts. In every
  cryptographic input, `host` is the host of the PC that is being talked to.
- All Python in `vpc/` runs on 3.10 (girni) up to 3.14 (mercy's system Python): no `asyncio.TaskGroup`, `asyncio.timeout`, `except*`,
  `typing.Self` or `tomllib`.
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
vpc/systemd/          vpc-root.service, vpc-agent.service (user unit)
vpc/tests/            pytest; vpc/tests/e2e/ the end-to-end run, vpc/tests/real/ the run on a real PC
vpc/pytest.ini        `pythonpath = ..`: makes vpc/ the root folder of its tests, so that the bot's conftest.py is not loaded for them
vpc/requirements.txt  agent venv
vpc/install.sh, vpc/uninstall.sh
```

`vpc/pcs.json`:

```json
[{"name": "mercy", "host": "pc.docketrun.in", "shared": false, "letter": "M", "shape": "circle", "place": "home desktop",
  "line": {"fill": "#5B4BD6", "on_fill": "#FFFFFF", "light": "#5141C4", "rail": "#5141C4", "dark": "#A99BFF"}},
 {"name": "girni", "host": "pc-girni.docketrun.in", "shared": true, "letter": "G", "shape": "square", "place": "office server, shared",
  "wake": "04:42:1a:1b:a6:0c",
  "line": {"fill": "#F29A1F", "on_fill": "#1F1400", "light": "#9A5300", "rail": "#B36200", "dark": "#FFB454"}}]
```

The page of the first PC serves all of them. A PC accepts that page and its own (`origins`), so mercy accepts no page but its own. `wake` (optional) is
the hardware address of the network port through which this PC can be switched on. The installer writes it into `agent.json` of the other PCs only, never
into `config.json`, which everybody can read.

Installed on a PC:

| Path | Owner, mode | Holds |
|---|---|---|
| `/opt/vpc/vpc/` (the Python package), `/opt/vpc/web/`, `/opt/vpc/door/vpc-door`, `/opt/vpc/{sessions,projects,face_guard}.py` (the bot's own modules) | root, 0755/0644 | code and page |
| `/usr/local/bin/vpc` | root | calls `/usr/bin/python3 -I /opt/vpc/vpc/root/cli.py` |
| `/etc/vpc/root.json`, `/etc/vpc/bot.env` | root 0600 | config of vpc-root; `TELEGRAM_BOT_TOKEN` copied from the bot's `.env` |
| `/var/lib/vpc/{pin.json,devices.json,root_key.pem,state.json,pending-*.json,packages.txt}` | root 0600 | PIN hash, devices, root key, counters, changes in flight, the apt packages that the installer added |
| `/var/log/vpc/audit-YYYY-MM.log` | root:adm 0640, `chattr +a` | audit log |
| `/run/vpc/root.sock`, `/run/vpc/term.sock` | root:`<user group>` 0660, root 0600 | vpc-root's socket; tmux socket of the root terminals. The folder stays when vpc-root restarts |
| `~/.config/vpc/agent.json` | user 0600 | config of agent and door, with the front key |
| `~/.config/vpc-front/` (mercy only) | user 0700 | link certificate, the front keys of all PCs, `server.env`, `labels.txt` (install.md 1) |
| `~/.local/state/vpc/` | user 0700 | `certs/` (door), `prefs.json`, `terms.json`, `speed.json`, `usage.json` (traffic by hour, day and month), `agent-state.json` |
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
 "wake": {"girni": "04:42:1a:1b:a6:0c"}}
```

girni: `"host": "pc-girni.docketrun.in"`, `"shared": true`, `front.addr` `pc-girni.docketrun.in:443`,
`"origins": ["https://pc.docketrun.in", "https://pc-girni.docketrun.in"]`, `"wake": {}`.

`/etc/vpc/root.json`:

```json
{"pc": "mercy", "host": "pc.docketrun.in", "shared": false, "user": "mercy", "uid": 1000,
 "owner_ids": [123], "bot_ids": [456], "origins": ["https://pc.docketrun.in"],
 "switches": {"unlock_hours": 4, "idle_minutes": 15, "danger_minutes": 0, "pin_days_computer": 1, "pin_days_phone": 30, "bio_days": 30,
              "web_unused_days": 90, "web_max_days": 365, "max_browsers": 10,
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

`vpc-door --config ~/.config/vpc/agent.json` (a child of vpc-agent). It keeps the links of section 3 and serves every visitor stream as HTTPS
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
| `GET /assets/…`, `/fonts/…`, `/icons/…`, `/vendor/telegram-web-app.js` | static | hashed assets `Cache-Control: immutable`, others `no-cache` |
| `GET /config.json`, `/sw.js`, `/manifest.webmanifest`, `/offline.html` | static | `config.json` `no-store`, `sw.js` `no-cache` |
| `GET /ws/rpc`, `/ws/term`, `/ws/screen` | proxied to the agent's `agent.sock` | `Origin` must be in `origins`, else 403; no compression |
| `GET /dl/<token>` | proxied | adds `Access-Control-Allow-Origin: https://web.telegram.org` |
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
{"pc": "mercy", "build": "2026-12-24.1", "bot": "<bot username>", "caa": false, "pcs": [ …the entries of vpc/pcs.json without `wake`… ]}
```

`caa`: the DNS has a CAA entry for this host that names this PC's ACME account. The installer looks it up; until it is `true` the app says that
the server could get a certificate of its own (ui-shell.md 7).

## 5. Browser ↔ PC: the rpc socket `wss://<host>/ws/rpc`

Text frames, one JSON object each. Before `ready`: at most 8 KiB per message, 10 s until the first `auth`, `pair` or `web_begin` (a browser
whose number is still to be typed keeps its socket until `expires`), at most 32 unauthenticated sockets on the PC and 8 per address. After
`ready`: 1 MiB from the browser, 8 MiB from the PC. The agent pings every browser socket (this one, `/ws/term`, `/ws/screen`) every 20 s and closes it
when no pong comes within 10 s (aiohttp: `heartbeat=20`), so a phone that vanished counts as gone after half a minute.

### 5.1 Handshake

Device key: ECDSA P-256, made with `crypto.subtle.generateKey(…, false, ["sign","verify"])`, kept as `CryptoKey` in IndexedDB database `vpc`,
store `keys`; one per page origin, paired with each PC separately. `device` = first 16 hex characters of `sha256(raw public key, 65 bytes)`.
WebCrypto signatures are raw `r||s` (64 bytes); Python converts with `encode_dss_signature`.

```
PC  → {"t":"hello","v":1,"pc":"mercy","host":"pc.docketrun.in","nonce":"<b64u 32 bytes>"}
app → {"t":"auth","device":"…","sig":"<b64u>","platform":"android|ios|tdesktop|weba|webk|browser","init_data":"…"?}
      sig = ECDSA-SHA256(device key, lp("vpc1 auth", host, nonce bytes))
      init_data is sent by /tg/ only, exactly as Telegram gave it
PC  → {"t":"ready","sid":"<b64u 16>","device":{"id":"…","label":"…","door":"tg|web","phone":true},
       "unlocked_until":null,"methods":["pin","bio","passkey"],"pin_set":true,"root_pub":"<b64u 65>",
       "pc":{"name":"mercy","host":"…","os":"Ubuntu 26.04","shared":false,"caa":false},"caps":{…},"switches":{…},
       "registry":[…with this PC's levels (`level_shared` applied) and texts…],"prefs":{…},"build":"…"}
   or {"t":"refused","code":"unknown_device|revoked|bad_signature|bad_init_data|not_owner|door_closed|locked_out","msg":"…"} + close 4001
```

`platform`: a phone or tablet sends `android` or `ios`, in the browser door too (an iPad that calls itself a Mac shows itself by its touch points); a
computer sends `tdesktop`, `weba`, `webk` or `browser`. **A device is a phone** (`phone`; the rules of section 7) exactly when it was paired with
`android` or `ios`, which is `platform` in `pair` and `os` in `web_reveal`. vpc-root keeps that; a later `auth` does not change it.

`methods`: how this device may unlock now. `pc.caa`: `caa` of this PC's own `config.json` (section 4), because the page of one PC serves all and each
has an entry of its own. `caps`: booleans and facts the app shows things by: `wifi, bluetooth, sound_out, camera, mutter, x11,
face_guard, extension, warp, rtc, docker, pm2, desktop` (false when nobody is logged in), `own` (the PC is not shared), `wake` (the names of the PCs that
this one can switch on, or false). Each area names its own (section 18).

### 5.2 Pairing with a code (first device, or when the PC is at hand)

The code is 16 random bytes `S` shown as 26 base32 characters (A-Z2-7, groups of 4), valid 5 minutes, 3 wrong tries, once. It comes from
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
| → PC | `{"t":"unlock","id":9,"seal":{…}}` | unlock with PIN, fingerprint token or passkey (section 6.1) → `{unlocked_until, reply?, need?: "pin"}`; after a fingerprint `reply` holds the next token, which the app stores in place of the old one |
| → PC | `{"t":"passkey_options","id":11}` | → `{challenge, rp_id, user_id, user_name, exclude, allow}`, before `create()` or `get()`; `rp_id` is the host of the page, also when the PC is the other one |
| → PC | `{"t":"passkey_register","id":12,"cred_id","spki","alg","client_data","auth_data"}` | after `create()` |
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
as a wrong PIN), `locked_out` (`extra.until`), `need_pin_setup` (no PIN on this PC yet), `need_danger` (a protected thing: `extra {why, act,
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
{"t":"root","id":8,"body":body,"sig":b64u(ECDSA-SHA256(device key, lp("vpc1 act", host, body)))}
```

vpc-agent passes `body` and `sig` to vpc-root unchanged. vpc-root checks signature (over the exact bytes), `sid`, rising `seq`, unlock state, level
and, for `D`, a fresh seal (`pin`, `bio` or `passkey`; a browser with a passkey never by PIN alone). Then it runs the verb, or, for a `D` action
whose `by` is `A`, answers the agent `{"allow": {"act","args"}}` and the agent runs exactly those.

With `danger_minutes` above 0 the app sends a `D` action without `pin`, `bio` or `passkey` first; vpc-root takes it while the last proof of that
device is not older than that, and answers `need_pin` otherwise, whereupon the app asks and sends it again. What lets somebody in
(`auth.pin.change`, `vpc.pair.code`, `vpc.web.approve`) needs its own proof every time.

## 7. Levels, unlocking, sessions

| Level | Needs | Sent as |
|---|---|---|
| `L` look | a paired device; Telegram door: fresh `init_data`; browser door: unlocked | `req` / `sub` |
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
- `lock_all` ends every session's unlock and fingerprint token, stops screens and input, detaches terminal views (terminals keep running) and
  cancels uploads and downloads. No PIN: it only takes access away.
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

## 8. Agent ↔ vpc-root (`/run/vpc/root.sock`)

vpc-root accepts only `SO_PEERCRED` uid equal to `uid` of its config, and uid 0 (the command `sudo vpc …`, which uses the op `admin`). Lines of
JSON, at most 1 MiB. Request `{"id":1,"op":"…",…}`, answer `{"id":1,"ok":true,"data":…}` or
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
| `check` | `{sid}` → `{unlocked, unlocked_until, door, device}` (the agent asks before every `U` action) |
| `active` | `{sid}` |
| `end` | `{sid}` (socket closed) |
| `act` | `{sid, body, sig, opened_at}` → `{result}` or `{allow: {act, args}}` or `{change}` (section 11) |
| `passkey_options` | `{sid}` → `{challenge, rp_id, user_id, user_name, exclude, allow}` |
| `passkey_register` | `{sid, cred_id, spki, alg, client_data, auth_data}` |
| `bio_enroll` | `{sid, seal}` (seal with `pin`) → `{reply}` (section 6.1) |
| (root terminals and root files) | `term.root.attach` answers `{attach}`, `rfiles.download`/`.upload` answer `{token, offset?}` (through `act`); the agent wraps them in its own ticket or `/dl/`, `/up/` URL and then uses `term_attach` / `stream` |
| `log` | `{sid?, ev, detail}`: audit line of the agent (section 16): `use`, `change_kept`, `change_reverted` (its core; without `sid` for what it does by itself), `screen_open`, `screen_close`, `listen` (screen area), `camera` (devices area) |
| `forward` | `{app, title, body}` desktop notification to the chat (only while `notify.forward` is on) |
| `read` | `{what: "smart"\|"bmc"\|"terms"}` → harmless reads that need root: the rows `smart` of topic `slow`; girni's board as `{power_w, fans: [{label, rpm}], temps: [{label, c}]}` (cached 30 s); the root terminals, rows as in topic `terms` |
| `admin` | `{cmd, …}` from the agent (chat, topic `devices`) or `vpc`, reads and removals only: `status` → `{on, pin_set, devices: 3, browser_door: true}`; `devices` → `{rows: [{id, label, door: "tg"\|"web", phone: bool, origin, browser: "Chrome on Windows"\|null, last_used}], browser_door: bool}`; `remove {device}`, `remove_browsers`, `lock_all`, `off`, `deny_web {req}`, `close_door` → `true`. From uid 0 also `pair` → `{code, expires}`, `pin {new_pin}`, `on` and `log {verify}` |
| `term_attach` | `{sid, attach, cols, rows}` on a new connection; after `ok` the connection carries frames `[u8 type][u32 BE length][payload]`: type 0 bytes, 1 JSON (as section 13) |
| `stream` | `{sid, token}` on a new connection. A download → `{size: n\|null}` (null: a zip), and after that line the bytes until vpc-root closes. An upload → `{offset: n}`; after that line the agent sends the bytes from there and closes its writing side, and vpc-root ends with a second answer: → `{saved: path}`, → `{offset: m}` when the body ended early, or `ok: false` with `code` and `msg` (disk full, no permission). The browser gets that one (section 15) |

**Sources of `read`**, with nothing to install (both tried on 23 December). `smart`: the health page of each `/dev/nvme<n>` by `ioctl(fd, 0xC0484E41,
nvme_passthru_cmd)` (72 bytes; `opcode=2, nsid=0xFFFFFFFF, data_len=512, cdw10=0x02|(127<<16)`; in the answer byte 0 is the warning, 3 the spare %, 5 the
used %, 160 the media errors; study/a7-system.md 2). Neither PC has `smartctl` or `nvme`; a disk that is no NVMe gets no row. `bmc`, only where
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
today. `XDG_RUNTIME_DIR` is `/run/user/<uid>` when unset (the bot service has none). No agent running: `RuntimeError("The virtual PC is not running on <pc>.")`.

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
| `close_door` | → `true` (closes the browser door for every browser, section 5.3; only the app opens it again) |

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
| `claude-rc-bot`, `vpc-root`, `vpc-agent`, pid 1 | all | stop, disable, mask, signal | refuse: "The app itself hangs on this. Use 'Turn off virtual PC' under This app." |
| `user@*`, `user-runtime-dir@*` | all | stop, restart, disable, mask, signal | refuse: "The desktop, every open program and this app run in it. Use Log out or Restart under Power." |
| `NetworkManager`, `wpa_supplicant`, `systemd-resolved` | all | stop, disable, mask, signal | refuse: "Without it nobody can reach {pc} from here." |
| the same three | all | restart | danger: "The connection drops for a few seconds." |
| `warp-svc` | mercy | stop, disable, mask, signal | refuse: "Turn WARP off under VPN instead; that can go back by itself." |
| `dbus` | all | every one | refuse: "The running system does not survive that. Restart {pc} instead." |
| `gdm`; the processes `gdm*`, `gnome-session*`, `gnome-shell`, `Xorg` | all | stop, restart, disable, mask, signal | danger: "The desktop ends and every open program closes." On girni also the sentence that girni adds to `power.logout` |
| the user units `org.gnome.Shell@*`, `gnome-session*` | all | stop, restart, disable, mask | refuse: "Use Log out under Power." |
| `ssh.service`, `ssh.socket` | girni | stop, disable, mask, signal | refuse: "Only somebody at girni could undo this." |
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
it: girni's terminal server and the shells in it count like the two programs that run in its windows. Of `claude-rc-bot` only the main process
counts, because Claude sessions run in its cgroup and must stay endable. A container shows in the cgroup only as `docker-<id>.scope`; its name and
compose project come from Docker (`GET /containers/json` over `/var/run/docker.sock`, only `Id`, `Names` and `Labels` are read). When Docker does
not answer, a process in a container is `danger` on a shared PC: "A program in a container ends."
`check_pid(pid, pc, proc="/proc", containers=docker_names)` answers all this for a running process (`containers() -> {id: (name, project)}`, a test
passes its own); `proc.*` and `windows.force_quit` use it.

On a shared PC `sys.ntp`, `sys.time`, `sys.timezone` and `sys.ssh` answer `refused` ("Only somebody at {pc} could undo this."). Suspend and
hibernate are no actions at all.

### 10.3 Actions

**Core** (`actions/core.py`: ids `auth.*`, `vpc.*`, `change.*`, `job.*`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `auth.lock` | | L/R | | Locked. |
| `auth.pin.set` | | L/R | | only while no PIN exists; the new PIN is `new_pin` in the seal |
| `auth.pin.change` | | D/R | hold | "Change the PIN of {pc}?" (seal: `pin`, `new_pin`) |
| `auth.bio.remove` | | U/R | tap | "Stop unlocking with fingerprint on this device?" |
| `vpc.devices.rename` | device str(16), label str(40) | U/R | | |
| `vpc.devices.remove` | device str(16) | U/R | tap | "Remove {label}? It has to be paired again." |
| `vpc.devices.remove_browsers` | | U/R | tap | "Remove every browser?" |
| `vpc.pair.code` | | D/R | hold | "Show a code that lets one more device control {pc}?" → `{code, expires}` |
| `vpc.web.approve` | number str(9) | D/R | hold | "Let the browser showing {number} control {pc}?" → "Browser connected." |
| `vpc.web.door` | open bool | U/R | | |
| `vpc.lock_all` | | L/R | tap | "Lock everything? Screens and terminal views end; terminals keep running." → "Locked." The app runs it on every PC that it is connected to |
| `vpc.off` | | U/R | hold | "Turn the virtual PC off on {pc}? The app no longer reaches {pc}; its terminals and programs go on running. Only `sudo vpc on` at the PC turns it on again.{note}" (`{note}`: ui-shell.md 7) |
| `vpc.audit` | before int?, limit int(1..200) | L/R | | query → `{rows: [{seq, ts, device, label, ev, detail}], more: bool}`, newest first; with `before` only rows with a smaller `seq` (section 16) |
| `vpc.prefs.set` | key str(40), value str(4000) (JSON text) | U/A | | pins, order, haptics, search use counts (sent back in `ready.prefs`) |
| `change.keep` / `change.undo` | id str(24) | U/A | | agent changes |
| `change.keep_root` / `change.undo_root` | id str(24) | R/R | | vpc-root changes |
| `job.cancel` / `job.cancel_root` | id str(24) | U/A, R/R | tap | "Stop {title}?" |

`vpc.audit` and `auth.lock` are `L` but run by vpc-root, so the app sends them as `root` messages too: the rule is "`by` R → `root`".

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
| `svc.protected` | same | D/R | hold | "{op} {unit}? {why}" |
| `container.op` | id str(64), op enum(start\|stop\|restart) | R/R | tap (stop) | "{op} {name} on {pc}?" |
| `container.protected` | same | D/R | hold | "{op} {name}? {why}" |
| `pm2.op` | id int(0..9999), name str(100), op enum(start\|stop\|restart) | U/A (`level_shared` D) | tap (stop, restart) | mercy: "{op} {name} on {pc}?" girni: "{op} {name}? Colleagues use it: counting or uploads wait until it runs again." Needs `pm2` |
| `pkg.simulate` | op enum(upgrade\|install\|remove), names list(str,200)? | L/A | | query → `{install:[], remove:[], upgrade:[], refused: str?}`; with `refused` (a protected package would go, 10.2) the three `pkg.apt` changes answer `refused` too. The commands stand below this table |
| `pkg.apt.refresh` | | R/R | | job |
| `pkg.apt.upgrade` | names list(str,500)? | D/R | hold | "Upgrade {n} packages on {pc}? {warning}" job |
| `pkg.apt.install` / `pkg.apt.remove` | names list(str,50) | D/R | hold | "Install/Remove {list}?" job |
| `pkg.snap.refresh` | name str(60)? | R/R (`level_shared` D) | tap | job |
| `pkg.snap.install` | name str(60), classic bool? | D/R | hold | "Install the snap {name} on {pc}?" job. `classic`: the snap asks for full access to the PC (snapd names it in its refusal, and the page then offers it) |
| `pkg.snap.remove` | name str(60) | D/R | hold | job |
| `pkg.firmware.update` | device str(64) | D/R | hold | "Update firmware? Do not switch {pc} off while it runs." job |
| `power.lock` | | U/A | tap (shared) | "Lock the screen of {pc}?{note}" → "Screen locked." (`{note}`, also in the next but one: " Somebody used it 3 min ago.", from `idle_s` of the topic `sessions`) |
| `power.unlock` | | D/A | hold | "Unlock {pc}'s desktop? Anybody at the screen can use it." → `{changed}` (section 7) |
| `power.screen_off` | | U/A | tap (shared) | "Switch the screens of {pc} off?{note}" |
| `power.screen_on` | | U/A | | |
| `power.profile` | name enum(performance\|balanced\|power-saver) | U/A | | |
| `power.impact` | | U/A | | query → `{running: [{name, why}], users: [{user, idle_s}]}`: what of `GIRNI_DEPENDS` runs now, who is logged in. The app asks it before Log out, Restart and Power off and fills `{list}` with the names |
| `power.logout` | | D/A | hold | mercy: "Log out? Apps close and the PC waits at the login screen. Its screen, windows and desktop settings come back here only when somebody logs in at the PC or it is restarted." girni adds: "The licence app and data uploader in terminal windows stop and do not start again." |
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
| `net.wifi.forget` | uuid | R/R | tap (rev if active) | "Forget {name}?" |
| `net.wifi.share` | uuid | D/R | hold | "Show the password of {name}?" → `{password, qr}` (never logged) |
| `net.wifi.radio` | on bool | R/R | rev (off), tap (off) | "Turn Wi-Fi {on} on {pc}?" → "Wi-Fi is {on}."; off is refused while Wi-Fi is the only link: "Use 'Off for a while'." |
| `net.wifi.off_for` | minutes enum(1\|5\|15) | R/R | timed, hold | "Wi-Fi off on {pc} for {minutes} min? {pc} cannot be reached until it is back." |
| `net.airplane_for` | minutes same | R/R | timed, hold | Wi-Fi and Bluetooth |
| `net.device.set` | iface str(16), up bool | R/R | rev if uplink, tap | "Turn the port {iface} {up} on {pc}?" |
| `net.ip.set` | uuid, method enum(auto\|manual), address str(45)?, prefix int(8..32)?, gateway str(45)?, dns list(str,3)? | R/R | rev, tap | "Change the address of {name}?{note} It goes back in 60 s unless you keep it." (`{note}`: " New: 192.168.1.20/24." or " It gets its address by itself.") |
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
| `speed.run` | | L/A | tap (shared) | "A test uses about {mb} MB and fills the line of {pc} for 20 s. Run it?" |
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
| `bt.forget` | address | U/A | tap | "Forget {name}?" |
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
| `print.testpage` | printer | U/A | tap | |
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
| `settings.reset` | id | U/A | tap | "Reset {label} to the default?" |
| `display.apply` | layout str(4000) (JSON: `[{connector, mode, x, y, scale, transform, primary, enabled, mirror_of?}]`) | U/A | rev-a, tap | "Apply the new display settings? They go back in 60 s unless you keep them." Keep also saves them for the next login (ui-settings.md 3) |
| `apps.icons` | ids list(str,100) | U/A | | query → `{id: data URL}` |
| `apps.launch` | id str(200), paths list(path,20)? | U/A | | |
| `apps.open` | target str(2000) | U/A | | `http(s)` URL or a path |
| `apps.autostart` | id, on bool | U/A | tap | |
| `apps.default` | type str(100), id str(200) | U/A | | `browser`, `mail`, `calendar`, `music`, `video`, `photos` or a MIME type |
| `apps.permissions` | id str(200) (of the topic `apps`) | U/A | | query → `{portal: [{app, table, id, allow}], snap: [{snap, plug, connected}]}`: what this app may do now. A row holds the arguments of the action that changes it, one of the next two (`connected` is its `on`) |
| `apps.permission` | app str(200), table enum(background\|screenshot\|wallpaper\|gnome\|devices\|location), id str(40), allow bool | U/A | tap | portal permission store (ui-settings.md 3) |
| `apps.snap_connect` | snap str(60), plug str(120), on bool | R/R | tap | |
| `windows.activate` / `windows.minimize` / `windows.close` | id int | U/A | | `close` asks the program, which may ask back on the PC's screen (GNOME Terminal does while something runs in it) |
| `windows.force_quit` | id int | U/A | hold | "Force quit {title}? Unsaved work is lost." Ends the window's process; for a protected one `need_danger` with `proc.protected` |
| `clip.get` | | U/A | | → `{text}` (only on request) |
| `clip.set` | text str(100000) | U/A | | "Copied to {pc}." |
| `notify.send` | title str(120), text str(1000) | U/A | | |
| `notify.forward` | on bool | U/A | tap (on) | not on a shared PC (colleagues' messages). "Forward {pc}'s notifications to your chat?" |
| `guard.lock` | | U/A | | Face Guard, mercy |
| `guard.unlock` | | D/A | hold | "Unlock Face Guard? The screen shows the desktop to anyone in the room." → `{changed, until}` (section 7) |
| `color.set` | device str(200), profile str(200)?, enabled bool? | U/A | | `colormgr` |
| `sys.sharing` | service enum(rdp\|vnc\|rygel), on bool | D/A | hold | "Turn {service} {on} on {pc}? While it is on, others can use this desktop or its files through it." (`grdctl`, user units; `vnc` only on X11) |

**Files** (`actions/files.py`). Paths are absolute. A name that is not UTF-8 is listed with `b` (b64u of its bytes) and sent back as `path_b`.

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `files.list` | path path, hidden bool, sort enum(name\|size\|mtime), desc bool, page int(0..100000) | U/A | | → `{path, parent, entries:[{name, b?, type: dir\|file\|link\|other, size, mtime, mode, owner, target?}], total, page_size: 200}` |
| `files.stat` | path | U/A | | → `{path, name, type, size, mtime, mode, owner, group, target?, mime, can_read, can_write}` |
| `files.read` | path, offset int, limit int(1..262144), tail bool | U/A | | → `{text?, b64?, size, binary, sha256?}` (sha256 when the whole file was read) |
| `files.preview` | path, page int? | U/A | | → `{data_url, pages?}` image, PDF page or video still |
| `files.write` | path, text str(262144), sha256 str(64) | U/A | | `busy` when the file changed since it was read; only files read whole (at most 256 KiB) are edited |
| `files.mkdir` | path | U/A | | |
| `files.rename` | path, name str(255) | U/A | | never overwrites |
| `files.copy` / `files.move` | items list(path,500), dest path, overwrite bool | U/A | | job |
| `files.trash` | items | U/A | tap | "Move {n} to the trash?" On girni: "girni empties the trash every 10 minutes." |
| `files.trash_list` | | U/A | | |
| `files.restore` | uris list(str,500) | U/A | | |
| `files.trash_empty` | | U/A | hold | "Empty the trash of {pc}? What lies in it is gone for good." |
| `files.delete` | items, typed str(255)? | U/A | hold | "Delete {n} for good?" `typed` = folder name when a folder is included |
| `files.chmod` | items, mode str(4), recursive bool, typed str? | U/A | tap | |
| `files.search` | root path, q str(200), content bool | U/A | | job; rows `{path, type, size, mtime, line?, text?}` (`line` and `text` with `content`) |
| `files.du` | path | U/A | | job; rows `{path, bytes}` |
| `files.upload` | dir path, name str(255), size int, mtime int (the file's `lastModified`, ms), overwrite bool | U/A | | → `{url: "/up/<token>", offset}` (section 15) |
| `files.download` | items | U/A | | → `{url: "/dl/<token>", name}` (folder or several: zip) |
| `rfiles.list`, `.stat`, `.read`, `.write`, `.mkdir`, `.rename`, `.copy`, `.move`, `.delete`, `.chmod`, `.search`, `.du`, `.upload`, `.download` | as `files.*` | R/R | as `files.*` | as root, with the same answers |
| `rfiles.chown` | items, owner str(64), group str(64), recursive bool, typed str? | R/R | tap | never follows links |

**Terminals** (`actions/terminal.py`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `term.folders` | | U/A | | → recent folders, project folders, home |
| `term.new` | folder path?, title str(60)?, cols int(10..500), rows int(5..300) | U/A | | → `{id}` |
| `term.attach` | id str(12), cols, rows | U/A | | → `{ticket}` for `/ws/term` |
| `term.history` | id, lines int(1..10000) | U/A | | → `{text}` |
| `term.paste` | id, text str(1000000) | U/A | | |
| `term.rename` | id, title str(60) | U/A | | |
| `term.close` | id, everything bool | U/A | tap | "Close {title}? What runs in it stops." (`everything`: also what it started) |
| `term.root.new`, `term.root.attach`, `term.root.history`, `term.root.paste`, `term.root.rename`, `term.root.close` | as above | R/R | as above | a root terminal of vpc-root |

**Screen** (`actions/screen.py`)

| id | args | lvl/by | guard, ask | text |
|---|---|---|---|---|
| `screen.open` | monitor str(40), codecs list(str,8), maxw int(320..3840), fps int(1..30), kbit int(200..12000), audio bool, rtc bool | U/A | | → `{ticket}` for `/ws/screen` |

Keys, pointer and clipboard of the screen go over its socket (section 14), not as actions.

### 10.4 Topics

`sub` returns `res` at once, then `ev` at the interval (and once right away). The level is that of the screen that shows it; in the browser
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
| `guard` | L | 2 s | `{state, reason, since, paused_until}` (mercy) |
| `terms` | U | 2 s | `{rows:[{id, title, root, folder, command, created, dead, status, viewers}]}` |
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

Started by the agent as `/usr/bin/python3 /opt/vpc/vpc/screen/main.py` with `XDG_RUNTIME_DIR`, `DBUS_SESSION_BUS_ADDRESS` and, on girni,
`DISPLAY`, `XAUTHORITY` read from `/proc/<gnome-shell pid>/environ`. stdin: first line the config `{"backend": "mutter"|"x11", "monitor",
"codecs", "maxw", "fps", "kbit", "audio", "view_only", "notice", "rtc"}`, then one client message per line. `view_only` and `notice` are the switches
`screen_view_first` and `screen_notice` of this PC (`ctx.switches`, section 18). stdout: `[u32 BE length][u8 type][payload]`, type 0 JSON to the app, 1
video, 2 audio (payload = header of 14.1 + data). `SIGTERM` or end of stdin: release all, close, exit.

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
action, a start) stands in the audit log, which the app shows under Activity; who is connected now stands in `status`. vpc-root sends the
messages with its own copy of the bot token (`sendMessage`, `parse_mode HTML`, `protect_content`, names escaped), with the buttons **OK**
(`callback_data "k"`, which the new chat panel dismisses) and **Lock everything** (`vpc:lock:<tag>`, `tag` = `views.tag(pc)`).

**`chat_buttons: false`** (section 2) holds until the new panel runs on that PC: the bot before it would take a tap on such a button and do nothing.
Then a message carries no `callback_data` at all, only `web_app` buttons, which need no bot: `web_ask` has **Check**, every other message **Open**
(`https://<host>/tg/?pc={pc}&view=devices`, the page Paired devices, where a device is removed and everything locked).

| Event | Sound | Text (first line bold PC name) |
|---|---|---|
| `paired` | yes | "New device: {label} ({platform}) can now control {pc}." |
| `web_ask` | yes, at most 3 a day | "A browser wants to control {pc}: {browser} on {os}, {same or not the same} network as your phone, {HH:MM}." Buttons **Check** (`web_app` → `https://<host>/tg/?pc={pc}&view=approve`, `<host>` = the page on which that browser asks, because that one is up) and **Not me** (`vpc:deny:<tag>:<req>`). One message, edited |
| `web_added` | yes | "{label} is connected." + **Remove** (`vpc:remove:<tag>:<device>`) |
| `lockout` | yes | "5 wrong PINs from {label}; it waits 15 minutes." / "… removed after 10." |
| `reverted` | no | "{what} on {pc} went back after 60 s." |
| `code_changed` | yes | "The virtual PC's code on {pc} changed." (hash over `/opt/vpc` differs from the last start) |
| `forward` | no | mercy's notifications when `notify.forward` is on (at most 20 an hour) |

Audit line: `{"seq", "ts", "pc", "device", "ev", "detail", "prev"}` where `prev` is the SHA-256 of the line before and `seq` goes on over the months;
also written to the journal. Events: `start, auth, auth_fail, unlock, unlock_fail, lock, lock_all, pair, web_ask, web_approve, web_deny, remove, act,
act_fail, use, screen_open, screen_close, listen, camera, change_kept, change_reverted, off, on`.

- **Every action that changes a PC leaves a line.** vpc-root writes `act` or `act_fail` for each `by: R` action and for each `D` action, allowed or
  refused; for a `D` action that the agent runs (desktop or Face Guard unlocked, log-out, desktop sharing) `act` means allowed and handed over. The agent
  core writes `use` for each other `by: A` action when it has answered without an error (an upload: when the file is saved), and for the lock that it
  sets by itself (section 7), and `change_kept` or `change_reverted` for a change of its own.
- **`log: false`**, no line:
  - what only looks: `vpc.audit`, `pkg.simulate`, `power.impact`, `net.public_ip`, `net.ping`, `net.history`, `net.ports`, `net.firewall.status`,
    `net.wifi.scan`, `speed.history`, `settings.list`, `settings.index`, `apps.icons`, `apps.permissions`, `clip.get`, `files.list`, `.stat`, `.read`,
    `.preview`, `.trash_list`, `.search`, `.du`, `rfiles.list`, `.stat`, `.search`, `.du`, `term.folders`, `.attach`, `.history`, `term.root.attach`,
    `.history`;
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
export type Pc = { name: PcName; host: string; shared: boolean; letter: string; shape: 'circle'|'square'; place: string;
  line: { fill: string; on_fill: string; light: string; rail: string; dark: string } };   // the core sets them as CSS variables
export function usePc(): Pc;                                   // the PC of the screen
export function usePcs(): Pc[];
export type Session = { state: 'connecting'|'offline'|'unpaired'|'locked'|'ready'; unlocked: boolean;
  caps: Record<string, boolean | string | string[]>; switches: Record<string, unknown>; actions: Map<string, ActionMeta> };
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
// UI kit: Screen, Section, Row, Toggle, Choice, SliderRow, TextRow, Meter, Spark, Tile, Button, HoldButton, Sheet,
// Empty, Loading, ErrorState, Badge, PcBadge, Segmented, SearchField, KeyRow, VirtualList, QrCode, toast()
// Telegram: tg (window.Telegram?.WebApp), inTelegram, isPhone, haptic(kind), useBackButton(fn), useMainButton(cfg),
// formatBytes, formatRate, formatDuration, formatAgo
```

**The pages** (`registry.PAGES`). `AreaDef.id`, the `panel` of every action (10.1) and of every settings row (10.5) is one of these, so search can open
the page of whatever it finds: `[pc, id]` for the four tabs, `[pc, 'settings', id]` for the others.

| Where | ids (package) |
|---|---|
| tabs | `overview` (P9), `screen` (P7), `terminal`, `files` (P8) |
| Network | `wifi`, `cable`, `addresses`, `vpn`, `hotspot`, `proxy`, `firewall`, `ports`, `usage`, `speed` (P10) |
| Devices | `bluetooth`, `sound`, `media`, `printers`, `cameras`, `drives` (P10); `displays`, `mouse`, `keyboard` (P11) |
| System | `power`, `processes`, `services`, `containers`, `logs`, `updates`, `users` (P9); `datetime`, `region`, `about` (P11) |
| Desktop | `appearance`, `dock`, `multitasking`, `notifications`, `search`, `apps`, `windows`, `clipboard`, `accessibility`, `privacy`, `sharing`, `color`, `accounts`, `guard` (P11) |
| the core itself (P6) | `paired`, `activity`, `app` (the core's actions; opened from Home) |

Each `vpc/web/src/areas/<area>/index.tsx` has `export default AreaDef | AreaDef[]`; the core loads them with
`import.meta.glob('../areas/*/index.tsx', { eager: true })`, so no area edits a shared file. What the PC sends without being asked the core shows
itself: the change bar, jobs, toasts and the sheet for an `ask` (Bluetooth pairing). `vpc/web/src/core/testing.tsx` exports
`renderArea(element, { pc?, caps?, topics?: Record<string, unknown>, act?: (id, args) => unknown, unlocked? })` for tests.

## 18. Inside the PC programs

**Agent areas** `vpc/agent/areas/<area>.py` (loaded like the actions) define `HANDLERS: dict[str, async (ctx, args) -> data]` for `by: A`
actions, `TOPICS: dict[str, Topic | Stream]`, and `SOCKETS: dict[str, async (ctx, ws, params)]` for `term` and `screen` (served at
`/ws/term`, `/ws/screen` after the ticket). `Topic(every: float | None, read: async (ctx, args) -> data)`, `Stream(run: async (ctx, args,
emit))` with `await emit(data)`; the core takes a topic's level from `registry.TOPICS`. Optional: `async setup(app)`, `async teardown(app)`, and `async
caps(ctx) -> dict`, the part of `caps` (5.1) that this area knows, asked at every `auth`; the core adds `desktop` and `own`. `Topic`, `Stream` and
`VpcError(code, msg, extra=None)` come from `vpc.agent.context`.

`ctx` gives: `pc`, `config`, `switches` (of this PC, from vpc-root's `hello`), `prefs` (dict, saved on change), `sid`, `device`, `door`,
`unlocked: bool`, `env()` (desktop session environment from the user systemd manager, read each call), `run(argv, stdin=None, timeout=20, env=None) ->
(rc, out, err)`, `root.log(ev, detail)`, `root.forward(app, title, body)`, `root.read(what)`, `jobs.start(title, coro(job)) -> job`
(`job.update(progress=None, line=None, rows=None)`), `guard(kind, what, seconds, save, apply, restore, keep=None) -> change` (agent `rev-a`; `keep` runs
after Keep, as displays need it), `emit(msg)` to this socket, `ticket(socket, params) -> str` (30 s, once), `transfer.download(name, writer: async
(write) -> None, size=None) -> url` and `transfer.upload(dir, name, size, mtime, overwrite) -> {"url", "offset"}` (section 15, served by the core),
`on_lock(callback)` (lock, lock_all, unlock run out: streams must stop and release), `paused(on: bool)` (the screen area reports `pause` and `resume` of
its socket with it, for section 7), `active(kind) -> int` (open `term` sockets, or `screen` sockets that are not paused; a speed test is `busy` while a
screen runs). `local_ctx(config)` gives the same without a browser session, for the chat socket and `vpc/tests/real`.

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
vpc-root's core checks arguments (`registry.validate`), level, unlock and seal before it calls a verb. The verb asks `protect`, because only it knows
which unit, container, process or package is meant, and raises `need_danger` or `refused`; a `….protected` verb still refuses what is `refuse`. Agent
handlers do the same for `svc.user`, `proc.signal` and `windows.force_quit`.

**Shared by both**, so that no rule exists twice: `vpc/common/files/` does the work of `files.*` and `rfiles.*` (standard library only, blocking,
so callers use a thread; errors are `VpcError`): one function per action of 10.3 except trash and preview, which need the desktop session and stay
with the agent; `search_command(root, q, content)`, `du_command(path)` and `copy_command(items, dest, move, overwrite)`, which return
`(argv, parse)` for a job; for section 15 `Upload(dir, name, size, mtime, overwrite)` with `offset`, `write(data)`, `finish()`, and
`zip_to(write, items)`. `vpc/common/term.tmux.conf` is the one tmux config. The bot's `sessions.login_env()`, `projects` and
`face_guard.call(method, path)` are imported, not written again.

The terminal bridge `vpc/common/ptybridge.py` (used by the agent's user terminals and vpc-root's root terminals):
`Viewer(argv, env, cols, rows, send: Callable[[bytes], None])` with `write(data)`, `resize(cols, rows)`, `ack(total)`, `close()`; it answers
tmux's terminal queries once and removes them, gathers 10 ms and applies the 128/32 KiB window of section 13.
