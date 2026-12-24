# R10. Published attacks on systems like this one, and the rules that stop them

Researched on 23 December 2026, 01:55 to 02:30, on top of a9, a10, a11, r1, r3 and r4. Marks: **[run]** a command on mercy or girni tonight; **[src]** source code or an official
document opened tonight; **[rec]** an advisory record read tonight (NVD, GitHub, OSV, Ubuntu); **[mine]** my conclusion, not tested. No test below has been run, because the app does not exist yet.

## 1. Answer

The design of a10 and a11 (paired device, a channel that ends on the PC, a PIN on the PC, the page served by mercy) stands. I found no published attack that breaks it if the rules
below are built in. Six things must change before going live:

1. **The server runs Traefik 3.7.17** (a9). Strangers can exhaust its memory through the compress middleware; the last fix is in 3.7.23 (17 December). That is a production change and needs his word.
2. **The bot key on girni is enough for a convincing look-alike app** that receives valid `initData`. Open the app from a second "launch bot" whose token is stored on no machine (M7).
3. **Pasted text can break out of bracketed paste** with xterm.js 6.0.0, so it must be cleaned (T5).
4. **Before login, only tiny messages.** a9's trial relay accepts 1 MiB and has 256 MiB of memory (W2).
5. **The PIN hash is readable by the user on both PCs** (a11 found the same): root-only copy, and new PINs that differ between the PCs (N1).
6. **a9's Coolify call leaves auto-deploy on**, which is the default (P2).

## 2. The attacks

### 2.1 Telegram Mini App
| ID | Attack and source | How it works; does it hit us | Rule | Test that shows the rule holds |
|---|---|---|---|---|
| M1 | A framing page, or a broken-into Telegram web client; [Telegram's script](https://telegram.org/js/telegram-web-app.js) [src] | In a frame the script obeys `window.parent` without checking its origin (except for styles) and posts every event to `*`. The parent can answer popups and can receive a biometric token. It hits us if framing is possible. | `frame-ancestors` as a header (section 3). Dangerous actions are confirmed in our own dialog and decided on the PC. No biometrics when `window.parent !== window`. | A page on another origin frames the app: it stays blank. |
| M2 | `tgWebAppData` stolen from the address; [RFC 9110 10.2.2](https://www.rfc-editor.org/rfc/rfc9110#section-10.2.2) (2022) | The signed data sits behind `#`. A redirect whose `Location` has no fragment keeps it, so an open redirect hands it to another site. The script also copies it to `sessionStorage`. `Referer` never carries it. | No redirect to another host, no `next=` or `url=` parameter, no third-party script. Remove the fragment with `history.replaceState` after the start [mine]. | No URL of the host answers with a foreign `Location`. |
| M3 | Replay of `initData`; [Telegram](https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app) | It is a bearer string until it is too old, and `auth_date` is not renewed while the app stays open. The relay or front sees it. | Ed25519 check, never HMAC on a PC. Age limit 1 h for pairing, 12 h when paired. Refuse duplicate keys (a9's Go check takes the first). It opens nothing without the device key signing a fresh value. | Changed field, other user, old date, HMAC forgery, no device key: all refused. |
| M4 | Start and URL parameters; [OpenClaw CVE-2026-25253](https://nvd.nist.gov/vuln/detail/CVE-2026-25253) (1 Feb 2026) | Anyone can send him a `t.me/…?start=` or `startapp=` link, so acting on it lets a stranger make his request. OpenClaw took the server address from the query and sent its token there. | A parameter only chooses a screen from a fixed list. Addresses and keys never come from the URL. `/start` ignores its payload, as today. | `?server=wss://example.org&startapp=reboot`: no other connection, nothing runs. |
| M5 | Script injection in Mini Apps; [TENET](https://arxiv.org/abs/2608.17538) (18 Aug 2026) | Injected script reads what the app stores and uses the device key while the page is open. The paper found flaws in 30 of 37 apps it analysed. | `script-src 'self'`, Telegram's script served by us. Names from the PC (window, Wi-Fi, Bluetooth, file, device, terminal title) only through `textContent`. No token or PIN in web storage. | Name such things `<b>x</b>`: shown as text, no `b` element appears. |
| M6 | Holes in Telegram: [CVE-2024-33905](https://nvd.nist.gov/vuln/detail/CVE-2024-33905) (a mini app ran script in Web K), [CVE-2026-107181](https://nvd.nist.gov/vuln/detail/CVE-2026-107181) (7 Oct 2026, Desktop before 7.2.9 gave away its session files) | A stolen session opens the app with perfectly valid `initData`. Telegram is one factor only. | A new client is a new device and must be paired. Desktop 7.2.9 or newer. `openLink` only for `http` and `https`. | A second Telegram session sees only the pairing screen; every action is refused. |
| M7 | Look-alike app with the leaked bot key [mine, from the [Bot API](https://core.telegram.org/bots/api#editmessagereplymarkup)] | The holder changes the menu button or the buttons of old messages to his address. His page gets `initData` that is valid for this bot, because the signature names the bot and not the page. It then asks him to pair again (`sudo vpc pair`) and for the PIN, and passes both on. | A second bot only opens the app; its token is never put on a PC or the server (BotFather sets it up). The PCs accept only that bot id. The control bot links to it. | `initData` signed for the control bot is refused. |

### 2.2 Bots that control PCs
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| B1 | Old chat read with the key; [Checkmarx](https://checkmarx.com/blog/how-we-were-able-to-infiltrate-attacker-telegram-bots/) (1 Feb 2024) | `forwardMessage` by message number reads old messages and `getUpdates` takes new ones away. Protected messages cannot be forwarded. Deleting works for 48 hours, also for the holder. girni holds the key. | No screen picture, terminal text, code or PIN in the chat. Anything sensitive is sent with `protect_content=True` and deleted. A chat notice is never the only record. | Every send of PC output has `protect_content`; each pairing is in the PC's log. |
| B2 | Rewritten buttons [src, Bot API] | The holder can swap the text and data of inline buttons, so a tap proves that he tapped, not what he read. | No chat button does root, power, network, pairing or approval. These happen in the app or need a typed one-time code. | A made-up `reboot` callback does nothing without the code. |
| B3 | Paths that skip the allow list: [callbacks](https://github.com/openclaw/openclaw/security/advisories/GHSA-w5ww-7chg-mxcq), [files fetched before the check](https://github.com/openclaw/openclaw/security/advisories/GHSA-h656-5vcf-cm23) (OpenClaw 2026) | Today's handlers call `allowed()` first [src]. Uploads and new update types must do it too, and only in private chats (a10 fault 7). | Check the user number before anything else, also before `get_file`. | Every handler, with a foreign id and from a group: nothing happens, nothing is fetched. |
| B4 | Token in logs: [OpenClaw CVE-2026-32982](https://github.com/openclaw/openclaw/security/advisories/GHSA-xwcj-hwhf-h378) | Download errors printed URLs that contain the token. Today no journal line holds a token-shaped string [run: 0 of 4856 on mercy, 0 of 18 on girni]. | Keep `httpx` at WARNING and never log request URLs. | The same count after uploads that fail is 0. |

### 2.3 Web terminals
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| T1 | Output that makes the terminal type: [CVE-2019-0542](https://github.com/advisories/GHSA-mc23-976p-j42x) | Old xterm.js echoed attacker text back as input. 6.0.0 answers such queries only in fixed formats [src]. | A current pinned version, no parser handler that sends data back, no attach addon. | Write status queries into the terminal: only fixed replies reach the PC. |
| T2 | Clipboard by escape sequence (OSC 52) | `addon-clipboard` 0.2.0 answers a read request by typing the clipboard into the terminal and writes without asking [src]. The core ignores OSC 52. r3's `set-clipboard on` lets any printed text set tmux's buffer (tmux manual). | No clipboard addon. A write only fills a "Copy" button that shows the text first. Reads are ignored. | `ESC]52;c;?` sends nothing; a write changes the clipboard only after the tap. |
| T3 | Title injection and window reports; [xterm.js guide](https://xtermjs.org/docs/guides/security/) | A program chooses the title. Reporting the title back is off by default [src]. | Title only through `textContent`; leave `windowOptions` empty. | A title with `<b>` shows as text; `ESC[21t` sends nothing. |
| T4 | Links whose text differs from the address (OSC 8) | The default handler asks with `confirm()` and opens `http(s)` only [src]. r3 sets no handler of its own for these links. | An own `linkHandler` that shows the whole address, accepts `http(s)` only, then calls `openLink`. | A `javascript:` link is refused; a link with a false text shows its true address. |
| T5 | Paste that leaves the bracket; [Konsole 392554](https://bugs.kde.org/show_bug.cgi?id=392554) | 6.0.0 wraps pasted text without removing ESC [src `Clipboard.ts`]. A clipboard that holds the end mark types the rest into the shell, perhaps a root shell. 6.1.0-beta.340 (r3's choice) replaces ESC [src]. | Strip control characters in the page and again on the PC. Ask before pasting more than one line. | Paste `a ESC[201~ b`: the PC receives exactly one end mark. |
| T6 | [WeTTY CVE-2026-49864](https://nvd.nist.gov/vuln/detail/CVE-2026-49864) (2026) | A "download" sequence in output became script that typed into the SSH session. | Output can never start a download, a notice or a link by itself. | Code review of every handler that reads output. |
| T7 | [Cockpit CVE-2026-4631](https://nvd.nist.gov/vuln/detail/CVE-2026-4631) (7 Apr 2026, 9.8) | Login fields went into the `ssh` command line before authentication. Cockpit is not installed [run]. | No client value in a command line: argument lists, `--` before names, nothing processed before the signature check. | A host or network name starting with `-o` arrives as plain data. |
| T8 | [ttyd](https://github.com/tsl0922/ttyd) defaults | Read-only unless `-W`; origin check only with `-O` [src]. ttyd and WeTTY are not installed [run]. | Do not add ttyd, WeTTY or Cockpit as a shortcut. | No new web terminal or listener on the PCs. |

### 2.4 Screen, mouse and keyboard in a browser
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| R1 | [noVNC CVE-2017-18635](https://nvd.nist.gov/vuln/detail/CVE-2017-18635) | The desktop name sent by the server was inserted as HTML. | As M5. | As M5. |
| R2 | [Guacamole CVE-2024-35164](https://nvd.nist.gov/vuln/detail/CVE-2024-35164) (2 Jul 2025) | The gateway's terminal emulator trusted console codes: code execution in the gateway. | The relay never parses terminal or screen bytes; tmux and decoders run as the user. | The relay has no such parser. |
| R3 | [MeshCentral CVE-2024-26135](https://nvd.nist.gov/vuln/detail/CVE-2024-26135) | Another website opened the control WebSocket with the victim's cookie. | No cookie and no source address counts as proof on any socket; exact `Origin` on top. | Upgrade with a foreign `Origin`: 403. |
| R4 | Keys that stay down [mine, r1] | A dropped connection leaves Ctrl or a mouse button pressed. | The PC releases everything on close, on `release` and after 2 s without a heartbeat. Input only while that session shows a screen. Counters in the channel refuse replays. | Hold Shift and cut the network: released within 2 s. A replayed record ends the session. |
| R5 | A clipboard limit held only by the client: [RustDesk CVE-2026-100417](https://nvd.nist.gov/vuln/detail/CVE-2026-100417) | The other side ignores the limit. | Clipboard moves only on a tap or a paste gesture; the PC checks direction, size and an open screen session. | A `clip` message without an open screen is refused. |
| R6 | Typing that lands in the chat [mine, r1] | When focus leaves the frame, keys, also a password, go into Telegram's message box and Enter sends them. | Show whether the keyboard is captured, cover the screen when it is not. The bot deletes stray text during a session and never logs it. | Click into the chat and type: the cover appears, the message disappears. |

### 2.5 WebSocket relay or front (a9's relay, or a11's front on mercy)
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| W1 | Cross-site hijacking (R3) | `coder/websocket` 1.8.17 admits the request's own host and also a missing `Origin` [src]. | On the browser path require the exact `Origin`; authenticate in the first message. | A missing `Origin` is refused. |
| W2 | Memory bombs; compressed ones: [websockets CVE-2018-1000518](https://github.com/advisories/GHSA-6g87-ff9q-v847) | a9's trial allows 1 MiB before the first check (`main.go:243`) with a 256 MiB limit: a few hundred parallel strangers end it [mine, computed]. | 8 KiB until authenticated, few unauthenticated sockets (32 in all, 5 per address), no compression, explicit `max_size`, bounded queues. | A 9 KiB first message closes with 1009; 500 idle sockets leave memory flat. |
| W3 | `h2c` smuggling; [Bishop Fox](https://bishopfox.com/blog/h2c-smuggling-request) (8 Sep 2020) | Traefik passes `Upgrade: h2c` on by default; a backend that speaks it gives an unchecked tunnel. | Never enable cleartext HTTP/2 behind the proxy. | A request with `Upgrade: h2c` gets no 101. |
| W4 | Library holes: Go vulnerability database, GO-2026-7037 to -7052 (8 Dec 2026) | `net/http` memory and CPU exhaustion, fixed in Go 1.26.12 [rec]. | Build with Go 1.26.12 or newer and `golang.org/x/net` 0.64.0 if it is used. | `govulncheck` reports nothing. |

### 2.6 Traefik and Coolify
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| P1 | Traefik [GHSA-x5pf](https://github.com/traefik/traefik/security/advisories/GHSA-x5pf-cqh3-2gv8), [GHSA-3rh5](https://github.com/traefik/traefik/security/advisories/GHSA-3rh5-223h-cpwr), [GHSA-jh7r](https://github.com/traefik/traefik/security/advisories/GHSA-jh7r-pf92-7jp8) (12 Nov to 18 Dec 2026) | No login needed. Coolify adds the compress middleware to each app with gzip on, with zstd, br and gzip [src], so a stranger can exhaust the memory of the shared proxy, and the app goes down with it. The other advisories since 3.7.17 concern features this app does not use. | Proxy 3.7.23 or 3.8.3. Coolify's version list still offers only 3.7.20 and 3.8.0 [src], so the tag is set by hand. gzip off for our app. | The proxy's image tag on the server (look only). |
| P2 | Whoever controls Coolify or the repository; [Coolify advisories](https://github.com/coollabsio/coolify/security/advisories) (1 Dec 2026) | 4.7.13 (19 Dec) is the newest stable and every published advisory is fixed in a version up to it [rec]. The login, API token and push rights remain. Auto-deploy is on by default [src]. | `"is_auto_deploy_enabled": false`, deploy by hand, two-factor on Coolify. a11's TLS passthrough takes the server out of the trust chain. | A push to `main` starts no deployment. |
| P3 | Sibling sites | `docketrun.in` is not a public suffix [run], so every app below it is "same site" with ours. | No cookies, `rpId` and `Origin` exactly `pc.docketrun.in`, no CORS headers. | A socket or passkey answer from `x.docketrun.in` is refused. |
| P4 | A bad deploy that stays [mine] | A caching service worker keeps hostile code in the browser. | The worker caches no page or script; `sw.js` is served with `no-cache`. | After a new deploy the next opening runs the new build. |

### 2.7 Uploads and paths
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| U1 | Path traversal | `../`, an absolute path or a link leaves the chosen folder. | Base name only, no control characters; create with `O_EXCL` and `O_NOFOLLOW` in the resolved folder; overwrite after a second tap; size and free-space limits. | `../x`, `/etc/x`, a NUL byte and a link as target are refused. |
| U2 | Archives: [CVE-2025-4517](https://nvd.nist.gov/vuln/detail/CVE-2025-4517) (3 Jun 2025) | Python's `tarfile` "data" filter wrote outside the folder. | Never unpack an upload. If unzip is added later, only into a new empty folder with a patched Python. | Code review. |
| U3 | Downloads | Names can carry control or right-to-left characters. Telegram's `downloadFile` needs a plain public URL (a10, r1). | Download through the encrypted channel; never a public file URL on the relay; show odd characters escaped. | The relay's log and disk hold no file. |

### 2.8 sudo, polkit and the root helper
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| S1 | [pkexec CVE-2021-4034](https://ubuntu.com/security/CVE-2021-4034), [polkit CVE-2021-3560](https://ubuntu.com/security/CVE-2021-3560) | Flaws in handling the environment and the caller's identity. Both PCs are patched [run, rec]. | Use neither. `rootd` reads the caller with `SO_PEERCRED`, takes a fixed action name with typed values, runs argument lists with a clean environment and `python3 -I`, code owned by root. | Unknown action or extra value refused; `namei -l /opt/vpc` shows only root. |
| S2 | sudo [CVE-2025-32462](https://ubuntu.com/security/CVE-2025-32462); new [CVE-2026-155025](https://ubuntu.com/security/CVE-2026-155025), [CVE-2026-155918](https://ubuntu.com/security/CVE-2026-155918) (18 and 21 Dec) | The old one is patched [run, rec]. The new ones are not yet fixed by Ubuntu, but need command interception or SSSD rules. | `rootd` never calls sudo; keep the PCs updated. | No `sudo` in `rootd`'s code. |
| S3 | Root without sudo; [LXD](https://canonical.com/lxd/docs/latest/explanation/security/) | Both logins are in `docker` and `lxd` [run]; access to the LXD socket is full control. This adds to a10's fault 3. | Never present the PIN as protection against code that already runs as the user. | `id -nG`. |

### 2.9 PIN, fingerprint, passkey, pairing
| ID | Attack and source | How it works; does it hit us | Rule | Test |
|---|---|---|---|---|
| N1 | Offline guessing of the PIN hash [run, mine] | `pin.json` belongs to the user (0600) on both PCs. Six digits at 373 ms a try (a10) are 104 h on one core of girni and under 2 h at best on its 64 threads. Colleagues share that login, and mercy has the same PIN. | `rootd` takes the hash once into a root-only file and never reads the user's copy, which is deleted. New PINs of 8 or more digits, different on each PC. | The file is root 0600; reading it as the user fails. |
| N2 | Parallel guessing | Many tries slip in before the counter moves. | Count and `fsync` before checking, one check at a time, the count survives a restart. | 20 parallel wrong PINs: 5 are checked, then the pause. |
| N3 | Passkey without user verification | The library `webauthn` has `require_user_verification=False` by default [src]. | Check the "verified" flag, exact origin, `rpId` and a fresh challenge on the PC (a11's own code, or the library with `True`). | An answer without the flag, from another origin or replayed is refused. |
| N4 | Pairing phishing and prompt bombing: [RFC 8628 5.4](https://www.rfc-editor.org/rfc/rfc8628#section-5.4), [MITRE T1621](https://attack.mitre.org/techniques/T1621/) | A public page that can make the bot ask lets strangers ring until he approves. | a11's rules: the number is typed in the app, no button approves, one message, closing after refusals. | 1000 requests give one message and no approval. |
| N5 | Stolen biometric token | It is a password that the finger releases. | Random, per device, changed at each use, only its hash on the PC, dropped on PIN change and `/lock` (a10). | An old token is refused. |
| N6 | Hostile device names [mine] | A name with escape sequences or HTML reaches `vpc devices` in his terminal or a bot message. | Fixed word lists (a11), `repr` in the terminal, `html.escape` in the chat. | A name with ESC prints as text. |

## 3. Recommended way: exact calls

Headers from whatever serves the page:
```
Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self';
  connect-src 'self' wss://pc.docketrun.in wss://pc-girni.docketrun.in; worker-src 'self' blob:; manifest-src 'self'; base-uri 'none'; form-action 'none';
  frame-ancestors https://web.telegram.org https://webk.telegram.org https://weba.telegram.org      <- only on the path Telegram opens (a11: /tg/); 'none' elsewhere
Referrer-Policy: no-referrer    X-Content-Type-Options: nosniff    Strict-Transport-Security: max-age=31536000    Cross-Origin-Opener-Policy: same-origin
```
Send no `X-Frame-Options` and no `Access-Control-Allow-Origin`. No wildcard `*.telegram.org` (a10). Serve `telegram-web-app.js` ourselves (read tonight: 127,770 bytes, sha256 `baa788a6f686f4238db1b82ce8e76470930af7411b18b521ebb95a2c1480a267`).

```go
c, err := websocket.Accept(w, r, &websocket.AcceptOptions{CompressionMode: websocket.CompressionDisabled}) // the default; keep it
c.SetReadLimit(8 << 10) // raise to 1 << 20 only after the signature checks
srv := &http.Server{ReadHeaderTimeout: 10 * time.Second, IdleTimeout: time.Minute, MaxHeaderBytes: 16 << 10} // no SetUnencryptedHTTP2(true)
```
```python
websockets.connect(url, additional_headers=h, compression=None, max_size=1 << 20, max_queue=16)  # the client compresses unless told not to
verify_authentication_response(..., expected_rp_id="pc.docketrun.in", expected_origin="https://pc.docketrun.in", require_user_verification=True)
await message.reply_text(text, protect_content=True)
InlineKeyboardButton("Open girni", url="https://t.me/<launchbot>?startapp=girni&mode=fullscreen")
```
```js
const clean = s => s.replace(/\r\n?|\n/g, '\r').replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g, '');   // tried with node on mercy
host.addEventListener('paste', e => { e.preventDefault(); e.stopPropagation(); askThenPaste(clean(e.clipboardData.getData('text/plain'))); }, true); // then term.paste(t)
term.parser.registerOscHandler(52, data => { offerCopy(data); return true; });   // offerCopy ignores "?" and only shows a button
```
Coolify: add `"is_auto_deploy_enabled": false` to a9's create call. Proxy: `image: traefik:v3.7.23` in Coolify's proxy configuration (only with his word).

## 4. What works on which PC [run]

| Item | mercy | girni |
|---|---|---|
| Ubuntu, `/usr/bin/python3` | 26.04.1, 3.14.4 | 22.04.5, 3.10.12 |
| sudo | `sudo-rs` 0.2.13 is the default; sudo 1.9.17p2-1ubuntu3.3 | 1.9.9-1ubuntu2.8 |
| polkit, patched | 127-2ubuntu1.1 | 0.105-33ubuntu0.2 |
| `websockets` for `/usr/bin/python3` | not installed | 16.0 in `~/.local` |
| `python3-cryptography`, tmux | 46.0.5, 3.6a | 3.4.8, 3.2a |
| cockpit, ttyd, WeTTY, Telegram Desktop | none | none |
| Root-equivalent groups | sudo, docker, lxd | sudo, docker, lxd |
| PIN hash file | user-owned | user-owned, shared login |
| Other remote control, outside this app | AnyDesk 8.1.0; Deskflow 1.26.0 on 0.0.0.0:24800 ([CVE-2026-41476](https://ubuntu.com/security/CVE-2026-41476) unfixed by Ubuntu) | RustDesk 1.4.0 (before the 1.4.7 fix of [CVE-2026-73108](https://nvd.nist.gov/vuln/detail/CVE-2026-73108)), AnyDesk 6.3.0, KDE Connect |

Every rule in section 2 can be built on both PCs.

## 5. Traps
1. `frame-ancestors` does not fall back to `default-src` and does nothing in `<meta>` ([MDN](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/frame-ancestors)).
2. `showConfirm` and `showPopup` are answered by whoever frames the page.
3. HMAC `initData` can be made by anybody with the bot key, which girni holds (a10). Check `signature`.
4. `websockets` 17 needs Python 3.11, so girni stays on 16.x. The library's client compresses by default.
5. Coolify deploys on push unless told otherwise, and girni's GitHub token can push.
6. Coolify's proxy upgrade list is behind Traefik's fixes.
7. A chat button can be relabelled by a key holder, and a chat notice can be deleted within 48 hours.
8. Without bracketed paste mode, pasted new lines run at once whatever the xterm.js version is.
9. In Telegram Web the app sits under web.telegram.org, so its stored key is not the key of the same browser opened directly ([partitioned storage](https://developer.mozilla.org/en-US/docs/Web/Privacy/Guides/State_Partitioning)): two pairings.

## 6. What is impossible
- Protecting a page from the host that serves it, or from a break-in into web.telegram.org itself.
- Protecting girni from somebody who uses its login and can become root.
- Stopping a key holder from reading unprotected chat messages, changing the bot's messages or showing a look-alike page. Only a new token ends it.
- Taking back `initData` that was given away; it only grows old.

## 7. What must be installed or updated
- Server: Traefik 3.7.23 or 3.8.3 (production). Build: Go 1.26.12 or newer.
- PCs: `websockets` for `/usr/bin/python3` on mercy (apt 15.0.1 is offered, a9). These rules need nothing else.
- Page: pinned xterm.js without the clipboard and attach addons.
- Owner: a second bot in BotFather (free), Telegram two-step verification, Telegram Desktop 7.2.9 or newer where he uses it.

## 8. What other parts must know
- **Relay and deploy:** section 3; no redirects; auto-deploy off. With a11's passthrough the headers and W2 apply to mercy's front.
- **Terminal (r3):** T1 to T5. `set-clipboard on` needs the copy preview. Root shells stay with `rootd`.
- **Screen (r4):** R4, R5 and R6, enforced on the PC and not only in the page.
- **Bot:** B1 to B4, links to the launch bot, no approving or dangerous chat buttons.
- **PC service and `rootd`:** M3, N1, N2, S1, U1. **Browser door (a11):** N3, N4, P3, P4; a11 agrees on the typed number.

## 9. Open points for the owner
1. A second bot only for opening the app (recommended).
2. Updating the proxy on the production server.
3. New PINs, different on mercy and girni; the present one also stands in the chat of this session.
4. Deskflow on mercy and RustDesk on girni: update or switch off. The app does not make them safer.

## 10. Checklist before going live
- [ ] `curl -sI` on every page path shows section 3's headers; `http://` redirects only to the same name.
- [ ] Socket with a foreign or missing `Origin` refused; `Upgrade: h2c` gets no 101; `permessage-deflate` is not accepted (W1 to W3).
- [ ] A 9 KiB first message is closed with 1009.
- [ ] M3 and M7 tests pass on both PCs; a second Telegram session gets only pairing (M6).
- [ ] Paste, OSC 52, title, link and query tests run in the page's test suite (T1 to T5).
- [ ] Network cut with a key held: released (R4).
- [ ] Bot tests: foreign id, group, old button, made-up callback (B2, B3); token count in both journals 0 (B4).
- [ ] PIN files root-only, new PINs set, parallel wrong PINs stopped (N1, N2).
- [ ] Passkey without verification refused; flood of pairing requests gives one message (N3, N4).
- [ ] Upload names of U1 refused; unknown `rootd` action refused; `namei -l /opt/vpc` shows only root.
- [ ] `ss -ltnp` on both PCs shows no listener that the design does not name.
- [ ] Server, looking only: proxy tag, auto-deploy off, two-factor on Coolify.
- [ ] `security-sentinel` and `santa-reviewer` read the finished diff.

## 11. Not confirmed
- A reported Mini App sandbox escape in Telegram Desktop 7.5.1 on Windows ("CVE-2026-148392") has no NVD record and its repository answers 404.
- Whether `copyMessage` also refuses protected messages: the Bot API says so only for forwarding.
- Nothing was tried in a Telegram client, on the server or against a relay. Server versions are a9's readings.
- Whether the sudoers files use interception or SSSD rules; I did not read them.
