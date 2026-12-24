# Several PCs, one bot; and how a further PC joins

**UNFINISHED, stopped on 24 December, 14:03.** Nothing of it stands in contracts.md, PACKAGES.json, tests.md or install.md yet. What is open is listed at the end. Trials that prove part 1: `../study/listen/`
(`sim.py`: the rule in simulated time; `standin.py`: a Telegram as its server's source describes it; `both_listen.py`: today's bot against it).

## 1. The chat is at one PC (for the present release, mercy and girni)

### 1.1 What happens today, while the two do not reach each other (journal of mercy and a trial with today's code)

- Every 5 minutes girni begins to listen again and ends mercy's request; mercy asks again after about 1 s and ends girni's; girni then waits 300 s (`STEP_BACK`). Seen on mercy: 13:49:05, 13:54:04, 13:54:10. So 2 to 7 s of trouble in 300.
- Trial: in each round girni got what came during about 2.4 s; half of that mercy got too. So about 1 of 125 requests reaches girni, 1 of 285 only girni.
- **Nothing is carried out on the wrong PC, and nothing twice**: a button names its PC, and neither bot reaches the other. A tap for mercy that girni gets shows "mercy does not answer" and is lost; a typed login code can go astray; `/start` can be drawn twice.
- girni cannot be used from the chat at all, although it is on. When mercy's bot starts, it drops what was waiting.
- **What helps without any code**: stop mercy's bot; girni has the chat after at most 5 minutes; start it again and mercy has it back. In the trial no tap was lost, but taps live only 150 s at Telegram, so wait before tapping.
- **What a few lines on mercy could do**: a button "Give the chat to girni for 10 minutes" (mercy's `Listener.wanted` answers False for that time; tried). Nothing on mercy alone can stop girni's try every 5 minutes. The new listener below must not go to mercy alone with `PCS=mercy,girni`: against girni's old bot it would
  step back and girni would keep the chat. Until girni has it too, mercy's `.env` gets `PCS=mercy`.

### 1.2 The rule

1. The chat is always at one PC. Only that one listens, and it carries out only what names itself or nobody.
2. A request that names another PC is not confirmed. The listener confirms what came before it, stops, and that PC takes it up. So **no PC gives another one an order**, no ssh is needed, and girni gets no power over mercy nor mercy over girni.
3. Telegram decides who listens (the newer request wins, the older gets 409). It also works without any server.

Compared: the server in between as arbiter (needs state there, fails with it, and a second way for that case); one fixed first PC (today; needs a way between them). Both lose against Telegram, which is there whenever there is something to hear.

**A PC that stands by** asks `getWebhookInfo` every 4 s (every 30 s while the PCs reach each other). Something waits: it looks with `getUpdates(limit=1, timeout=0)` without an offset, which confirms nothing. Names itself: it takes the chat at once. Names nobody: after 4 s, plus 4 s for each PC before it in the order. Names
another PC: after 10 s plus the same, and then it says "girni does not answer." A 409 makes a listener stand by for 30 s; no answer from Telegram for 10 s does too. All waiting is by the monotonic clock.

Whose a request is: the PC in the button; `fg:…` and `/guard` belong to the PC with Face Guard; `/start`, words, files, `h`, `k`, `z` to nobody.

**Measured in the simulation**: 27,757 requests in seven kinds of worlds with 2 and 3 PCs, crashes, lost lines, lost answers: none done twice, none on another PC. Wait: 0.3 s in the middle, 5.3 s for 95 % without a way between the PCs, 1.8 s with one.

### 1.3 Each request once

- **Book** on each PC (SQLite, `~/.local/state/claude-rc-bot/book.sqlite`, the newest 5,000): the `update_id` is written and on the disk before anything happens, and only then confirmed. A repeat is known. What was begun and not ended when the PC stopped is told ("mercy stopped in the middle of: Stop GO_UDP. Look whether it
  was done."), never done again; files go on, because saving them twice is ruled out already.
- **Mark** on every button that ends or changes something, in place of the `<ts>` of ui-chat.md: made when the question is drawn, in memory, good once and for 60 s by the monotonic clock. A double tap is two requests with one mark. Unknown mark: the question comes again.
- **Old things**: messages older than 5 minutes when they are read (Telegram's own time, from the `Date` header of `https://api.telegram.org/`) are not carried out but named in one answer; files are asked about again. Taps older than 150 s are never delivered.
- **Another program with the same token** (an old copy of the bot too): in the trial it swallowed a quarter of all requests. A 409 although none of his PCs has the chat: go on listening, and tell him once a day.

### 1.4 The way between the PCs, through the server in between

For speed and for the first page, not for orders. Each agent keeps one WebSocket to `wss://<host of the other>/ws/peer` over the links that exist (header `Origin: https://<that host>`).

- **Who is there**: both root keys (contracts 6.1) by ECDH, salt = both nonces, HKDF `vpc1 peer`, two keys; vpc-root derives them (new op `peer_key {host, salt}`), the agent puts an HMAC and a rising number on each message. No new key, and the server cannot change anything even with a forged certificate.
- **How they come to know each other**: he, in the app, which is connected to both and has pinned both root keys: `vpc.peer.set {host, root_pub?}` (`D`) on each PC. Without `root_pub`: taken back. No file and no ssh.
- **All that one may ask the other**: `who` (has the chat?), `yours {update, panel, question?}` (take the chat now), `bye`, `card` (figures and number of sessions, no account name), `page`, `targets` (names of folders for files), `lock_all` (only takes access away; at most 6 an hour).
- To the bot: ctl `peer {pc, op, args}` and `peer_wait` (waits up to 50 s for something from the other PC).

### 1.5 What takes the place of `lead.py` and of ssh in `pcs.py`

| Today | Then |
|---|---|
| `lead.beat`, the file on girni, `silent_for`, `keep_files` | the rule of 1.2 and the book |
| `info` of the other PC for `/start` | `card`; every PC keeps its button, also one that does not answer from here |
| projects, sessions, starting, stopping, output, both logins, status, speed, devices | no call any more: the chat moves to that PC with the tap, which draws into the same message |
| `targets`, `keep_files`, `kept_files`, `receive` | `targets`; the question about files goes along with `yours`; the PC saves them itself |
| ctl `page`, `lock_all` of the other PC | `page`, `lock_all` |
| a result that comes after the chat has moved | a message of its own beside the panel, from the PC that did it |

### 1.6 A clock that is wrong (mercy started in 2022, then stood in September until the network came)

| Part | Then |
|---|---|
| today's bot | could not start without a name server: 136 starts in 12 minutes. The new listener waits inside, with pauses |
| listener, marks, waiting | monotonic clock only: no effect. Telegram's certificate begins on 12 November 2026, so with a clock before that no request goes through at all |
| vpc-root (`clock.py`) | locks, limits and unlocks run on from the last time written down and never go back: right |
| `init_data` | refused until a time server has set the clock, because it lies in the future. Safe, but the text "The app has been open too long" is wrong |
| **the door's certificate** | **a fault (read, not run)**: with a clock before its first day the stored certificate counts as invalid, a new order fails, and the next try comes after 4 minutes, then 8, 16, up to an hour. So the page can stay away long after the clock is right. It has to look again when the clock jumps. For P1 |
| passes of the web login (contracts 25.3) | to add: a PC whose clock no time server has set gives none |
| notifications | the signature carries a time; push services refuse it until the clock is right, and the chat has the message |

### 1.7 Packages (not in PACKAGES.json yet)

- **P23** (Opus, high), the bot alone: listener, book, marks, `pcs.py` without ssh, pages. After P14 and P16 have handed in; beside P21. It works through Telegram alone.
- **P24** (Opus, high), the way of 1.4: agent, vpc-root (one op, one area), the door (one path), a row in the app. After P1, P2, P4, P6 and P21; before P17.
- **P12** after both. **It cannot install girni over ssh any more**: `install.sh` has to run on the PC itself. Each PC makes its own front key and prints only the hash for the server; page and door come as a file of the release. Who starts it on girni (a Claude session there, or a way through another machine in the office) the lead decides.
- **Proof**: `standin.py` as a test service, two and three PCs as processes: takeover in the middle of a tap, a repeat, a double tap, both listening, a crash between book and action, a foreign listener, a clock that jumps; `sim.py` stays as a test of the rule.

## 2. A further PC joins (settled so far; built after mercy and girni run)

- **Two forms.** With a public address: everything. Without: the bot only. A Mini App needs an HTTPS address (`WebAppInfo.url`), so then there is no door, no menu button to an app, no login, no PIN. The programs are the same; adding the address later writes settings and starts the door. Several PCs on one bot work without an
  address too, by the rule of 1.2.
- **Address of a PC**: `pc-<six random letters>.<domain>`, so its name stays private and may change; names must differ among his PCs.
- **The server in between** lets a new PC in by a grant signed by the main PC, which the new PC shows in its first line (90 days, renewed by itself; a PC that comes back after months asks again). Traefik gets one rule for all, `HostSNIRegexp`, never `*`. That one line is cheap now and saves a change later.
- **Approval** as for a browser (contracts 5.3): the new PC shows a number, he types it on his phone. With it come the list of PCs, his phone as a connected device, and, if he wants, the bot of the others without typing a token.
- **Main PC = login PC**: the first one that is his alone and has an address. Whose only PC is shared gets the login there, for that PC alone, with a clear sentence; other PCs never trust it. "On the phone" means any device that controls already, or the code in a window at the PC, when neither phone nor Telegram is there.
- **Questions of the installer**: name; do others use it; address of the server (may stay empty, then two lists of what works and what does not, and a clear yes); the bot (same as the others, or a token); tap Start in the bot by link or QR, which proves the owner; PIN; name and password, or joining the login that exists; summary; at the end
  a page that tests each thing. The questions are one page of our own for both systems, on 127.0.0.1 with a key that works once. The token never stands in a command line, a log or an address.
- **Token**: `getMe`, name shown for confirmation; `getWebhookInfo` (used by another service?); 401 means revoked or wrong.
- **A bot of its own** is the advice for a PC that others use, because whoever holds the token reads the chat and its files. It ends finding 4 of `review/security-1.md`, for girni only together with a new token for mercy's bot.
- **What the bot sets up by itself** (Bot API 10.5): commands, menu button, name, description, short description, picture, no groups. Empty: set. Something else there: shown, and asked. Only BotFather can set the Main Mini App (`has_main_web_app` in `getMe` shows it; not needed by us); a domain for Telegram's login is not used.

## 3. Open

1. Part 1 into contracts.md (new section 26, rows in 2, 4, 8, 9, 10.3, 16), ui-chat.md (marks for `<ts>`, `lead.py`), security.md, tests.md, SPEC.md, install.md 1 and 3, PACKAGES.json (P23, P24, P12), messages to P0 and P1 in `elephant.md`.
2. Not measured on the real Telegram: that `getWebhookInfo` counts as its source says while somebody listens, that a look does not disturb the listener, how often it may be asked. First step of P23, with the test account that he allowed on 23 December (decision 18: yes; to be written into SPEC.md and visual-check.md 5).
3. Part 2 in full: screens and words, removing a PC, a new token on all PCs, the same name twice, changing bot or address later, each function of the bot without the app one by one with what takes the place of the yes in the app, more functions for the bot alone as his decision, `.deb`, packages, end-to-end tests of both forms.
4. Rows 56 to 69 of `review/OPEN-POINTS.md`: not begun.
