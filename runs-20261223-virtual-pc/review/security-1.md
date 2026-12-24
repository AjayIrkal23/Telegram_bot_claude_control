# Security review 1: the access side of Docketrun Assist

23 December 2026, on the uncommitted tree `/home/mercy/.cache/bot-next` as it stood at 13:11. Nothing in the tree was changed and none of
his services was touched. The proofs ran on a copy in `~/.cache/assist-work/security/tree`, where vpc-root, agent, door and front ran in test mode on sockets of
their own and on 127.0.0.1; the files are in `~/.cache/assist-work/security/proofs`.

## Verdict

**Pass, with four medium findings that should be repaired before his phone is connected.** No confirmed finding of high severity and no secret in
the code. I found no way for a stranger, the server in between, a foreign page or somebody with only his Telegram session to get in or to run something
beyond what security.md already admits.

| # | Severity | Finding | State |
|---|---|---|---|
| 1 | medium | The lock after 15 minutes does not come while a project is open in the editor: 240 minutes instead | confirmed by a test |
| 2 | medium | A change that could not be put back overwrites newer firewall rules or host names at the next start | confirmed by a test |
| 3 | medium (availability) | A stranger with four addresses keeps him out for as long as he likes | confirmed by two tests, one for each limit |
| 4 | medium | Files that go through the chat can be fetched by everybody who holds the bot's token, so by all of girni | not tried; from what the Bot API is known to do |
| 5 | low | The unlocked phone gives root for up to 4 hours without PIN or finger, also after the app was closed; security.md says otherwise | confirmed by a test |
| 6 | low | The whole activity log is readable in Telegram's app while it is locked | confirmed by a test |
| 7 | low | "Same network as your phone" is never said, and the server could fake it once it works | confirmed by a test |
| 8 | low, open work | "Lock everything", "Not me" and "Remove" under the PC's messages do nothing in the bot yet | read in the code |

## Findings

### 1. The idle lock does not come while the editor shows a project (medium, confirmed)

- **Where:** `vpc/agent/dispatch.py:62` (`session.used()` for every `req`), together with `vpc/web/src/areas/code/project/useTree.ts:58-63`, which
  sends `files.list` for each open folder every 20 s while the page is visible. The same rule for signed actions stands in `vpc/root/auth/signed.py:86`.
- **Who does what:** he opens a project in the browser of a computer and walks away. The page goes on asking by itself, each question counts as use, and
  vpc-root never sees 15 minutes without use. Whoever sits down there within 4 hours has the unlocked app, and with a terminal root.
- **Proof:** `proofs/test_idle.py`. Three `files.list` alone report "somebody is there" three times. With such a report each minute the unlock lasts
  **240 minutes**, without it 15. The two halves were tested separately, not with a real browser.
- **Smallest repair:** in `dispatch.py` count only what is no mere look: `if entry["log"]: session.used()`. In `signed.py:86` likewise
  `if level != "L" and entry["log"]:`. His hand is reported anyway by `active` (`useActivity` in `PcPage.tsx`). Contracts 7 has to say so.
  The first line was tried in a second copy: the proof no longer goes through, and the login, channel and unlock tests pass. The second was not tried.

### 2. An old way back overwrites what came later (medium, confirmed)

- **Where:** `vpc/root/undo.py:81-93` (`perform`), `vpc/root/wayback.py:86-88` (the notes of a failed undo stay) and `113-125` (`recover` runs all of
  it again at the next start).
- **What happens:** a firewall change is to go back. The old rule files are put back, but `ufw reload` fails, so the whole undo counts as failed and its
  notes stay, with a copy of the files. He later makes other changes and keeps them. At the next start of vpc-root, days later or after a restart of the
  PC, the old copy is written over `/etc/ufw/user.rules` and loaded. A port that he has closed since is open again. The same holds for the old DNS,
  address and connection commands, which run again; `/etc/hosts` is affected only when writing the file itself failed.
- **Proof:** `proofs/test_proofs.py::test_an_undo_that_failed_once_overwrites_later_changes_days_after`: a newer change is kept, vpc-root starts again,
  and "rules of monday" are written once more. Commands were recorded, not executed. Nobody can trigger this from outside; it needs a failed step.
- **Smallest repair:** `perform` keeps in the notes only the files and commands that failed. Tried in the second copy: the proof no longer goes through, the
  tests of undo and guard pass. In addition `WayBack.arm` should drop notes in state `failed`, because a newer change makes them worthless (not tried).

### 3. Four addresses keep the owner out (medium, availability, confirmed)

- **Where:** `vpc/agent/server.py:14,58` (32 sockets before login on the PC, 8 per address) and `vpc/door/visitors.go:12,84` (64 connections; one gives way
  only when an address has more than 16). The front has the same shape: 200 per PC, 64 per address (`front/pool.go`, `front/front.go`).
- **Who does what:** a stranger opens 8 WebSockets from each of four IPv4 addresses and opens each anew after its 10 s. That is 48 connections a minute per
  address, below the front's 60. The owner gets 503. At the door 16 connections from each of four addresses do the same, and nobody is "greedy".
- **Proof:** `proofs/test_proofs.py::test_four_addresses_keep_the_owner_out` ("the owner gets 503"), and `tree/vpc/door/proof_test.go` ("owner let in:
  false"). The steady renewal over the front is calculated, not run.
- **What it costs him:** remote access through the app while it lasts. The chat, and connections that stand already at the agent, go on. security.md 1
  names the limit of 32 but not this consequence.
- **Smallest repair:** keep the shares per address and raise the totals: 256 at the agent, 512 at the door and at the front. Then it takes 32 addresses
  instead of 4. Better, and still small: keep a quarter of the agent's places for addresses from which a paired device has logged in lately.

### 4. The bot's token opens the files of the chat (medium, not tried)

- **Where:** `vpc/common/files/telegram.py:132-144` (`post`: `sendDocument`, `sendMediaGroup` without `protect_content`), and everything that he sends to
  the bot for a PC.
- **Who does what:** a colleague at girni's shared login reads the token from the bot's `.env` there. He knows the chat (it is the owner's id) and counts up
  the message numbers with `forwardMessage` to a chat of his own. He gets each document that mercy has sent and each file that the owner has sent to
  the bot, also old ones.
- **Why it is worse than written:** security.md 1 says that the token "reads new chat messages". With the files of contracts 22 it reaches files of mercy,
  a PC on which that colleague has no login. vpc-root's own messages carry `protect_content`, the files do not.
- **Confidence:** medium to high. That `forwardMessage` takes any message of the chat by its number is my knowledge of the Bot API; the documentation that I looked up
  only confirms what `protect_content` does. Nothing was sent to Telegram. A test bot with two chats settles it in five minutes.
- **Smallest repair:** say it where he decides, in the sheets of `files.to_chat` and `vpc.chat.files` and in security.md 1: "Everybody who can log in to girni can
  fetch it too." `protect_content` would close it, but then he can no longer save the file. The real end is a bot, and so a token, of its own for each PC.

### 5. Four hours of root for whoever holds the unlocked phone (low, confirmed; a decision, but written wrongly)

- **Where:** `vpc/root/auth/sessions.py:28-31` and `unlock()`: a phone that unlocked by finger has no idle end. `term.root.new` and all of `term.*` ask nothing more.
- **Who does what:** within 4 hours of his last fingerprint somebody opens the app on the unlocked phone, takes a root terminal and runs `vpc pin` or `vpc pair`. The
  questions for the PIN at dangerous actions do not stop him, because a terminal can do the same.
- **Proof:** `proofs/test_window.py`: the app is closed, 3 h 50 min later a new connection gets a root terminal without any proof.
- **Judgement:** contracts 7 and decision 9 of SPEC.md want the 4 hours. But security.md 1, first row, promises "PIN or fingerprint for everything above
  look". Either correct that row, or let the phone lock after `idle_minutes` like every other device: `long = False` in `unlock()`. One finger opens it again.

### 6. The activity log needs no unlock in Telegram's app (low, confirmed)

- **Where:** `vpc/common/actions/core.py:32` (`vpc.audit` is `L`).
- **Who does what:** somebody with the unlocked phone but without PIN reads the page Activity: paths of files that were opened or deleted, names of projects and
  devices, the e-mail address of a Claude login. security.md 1 says that only "figures" and the chat stay open.
- **Proof:** `proofs/test_locked.py`: locked, `rfiles.list` is refused, `vpc.audit` shows a folder name and an address.
- **Smallest repair:** level `U` for `vpc.audit`, one word here and in contracts 10.3.

### 7. The hint about the network in the question for a browser is wrong (low, confirmed)

- **Where:** `vpc/root/auth/web.py:30-35`. The agent hands over the address with its port (`vpc/agent/handshake.py:73`), `ipaddress` does not read that, and so
  the message always says "not the same network as your phone". A warning that is always there teaches him to ignore it.
- **And when repaired:** the address comes from the front. Whoever controls the server sees the phone's address and can write the same one for his own browser. The
  number that has to be typed still protects.
- **Proof:** `proofs/test_addr.py`, and `test_proofs.py::test_what_a_stranger_says_of_his_network`.
- **Smallest repair:** cut the port off in `_network`, as `household()` in `vpc/agent/server.py` does, or leave the half sentence out of the message.

### 8. The buttons under the PC's messages have nobody who hears them (low, open work)

- **Where:** `vpc/root/notices.py:41,60,121` send `vpc:lock`, `vpc:remove` and `vpc:deny`; `bot.py:38` (`ROUTES`) knows none of them, so a tap answers "That
  button is from before." There is no `/lock` yet either.
- **Why it counts:** security.md 1 and 6 build on them for a lost phone and for a stranger's question. This seems to be a package that is still to come. It has to be there,
  and be tested, before the first PC is live.

## The known doubt: `unlock` is not signed by the device

**No repair needed.** A program of the user does not need ten wrong PINs: it may send `admin remove` (or `off`) over the same socket and the device is gone
(`proofs/test_fuzz.py::test_a_program_of_the_user_needs_no_wrong_pins`). The number of the session, without which `unlock` does nothing, leaves the PC only
towards that device. So nobody outside gains anything. `passkey_register` is the same: such a program can open the lock of a connected browser, but no
root action, because each needs the signature of the device.

## Checked and found right

"T" was tested by me, "R" was read in the code.

**Front and door**
- R: only names of `PC_KEYS` are served; the key of a PC opens links for that PC alone, compared in constant time; the PC pins the front's certificate.
- R: one PROXY line at most, and Traefik writes it. The labels in install.md 2 must keep `proxyprotocol.version=1`, or all visitors share one limit.
- R: a stranger gets static files from one folder (`os.Root`), `ok`, and three sockets with an allowed `Origin`; `X-Vpc-*` is removed; downloads always come as
  `attachment`; no compression; strangers never cause an order for a certificate.
- T: `govulncheck` finds nothing in `front` and `vpc/door`, `pip-audit` nothing in `vpc/requirements.txt`. `telegram-web-app.js` has the SHA-256 of security.md.

**vpc-root**
- T: 6,000 broken `auth`, `pair`, `web_begin`, `web_reveal` and `web_resume`: only refusals, no exception, no message in the chat.
- T: 20 wrong PINs at once: at most 4 are answered as wrong, then the pause. A seal used twice, a seal of another session, an action after the lock: refused.
- R: Telegram's data is checked with Telegram's key only; device keys, passkeys, the number for a browser and its limits; pairing codes with tries per door.
- R: the signature covers the name of the PC, and the page refuses a PC that greets with another name. So girni cannot use what the phone signs for it at mercy.
- R: the socket takes the configured uid and root; `pair`, `pin`, `on` and `log` only root. Seals, tokens and PINs reach no log.
- R: all verbs in `verbs/`: argument lists, `--`, names looked up again; passwords only over standard input or in files that only root reads; every change
  notes its way back before it is made.
- T: root terminals in folders called `#(…)`, `a;`, `$(…)`, with a line break or quotes: nothing ran, each started in the right folder.
- T: recursive `chmod` and `delete` as root do not follow links; uploads refuse `../x`, `/etc/x`, NUL and a link as target.
- R: push goes only to the four known services; the pairing code on the desktop is not forwarded to the chat.
- T: 37 forms of command lines with a password: three stay readable (`xfreerdp /p:`, `lftp -u user,password`, `mongo --eval`). The page Processes shows them
  without unlock in Telegram. Worth three more patterns in `vpc/common/mask_words.py`.

**Agent and chat**
- R: levels are asked of vpc-root before each action; tickets and addresses are random, bound and short; the copy to another PC goes only to hosts of `pcs.json`.
- R: with only the Telegram session files come out of a PC only after a yes with a proof, for at most an hour, asked again each second while sending, and only
  into the owner's own chat. Files come in only into "From Telegram" and folders that he has allowed, never over a file, without dots at the beginning.
- R: a foreign page cannot open a socket, frame the app or make it act. It can put files into the list "Shared" (`sw.js:97`); the page asks before it sends any.

**Semgrep** (the MCP tool with its own rules, three calls): 106 files of `front`, `vpc/door`, `vpc/root`, the core of `vpc/agent`, `vpc/agent/claude`,
`vpc/common` and the chat's files; 12 hits, no error, none of them real:

| Hits | Where | Why it is noise |
|---|---|---|
| 4 × SHA-1 | `agent.py:107`, `chatfiles.py:141,206`, `vpc/root/notices.py:21` | short marks for buttons and names, no protection rests on them |
| 1 × certificate not checked | `vpc/door/links.go:62` | `VerifyConnection` compares it with the pinned SHA-256 at every connection |
| 1 × `math/rand` | `vpc/door/links.go:14` | only spreads the pauses |
| 2 × no `MinVersion` | `vpc/door/cert.go:46`, `front/hello.go:28` | `web.go` sets TLS 1.3 on the first; the second never finishes a handshake |
| 1 × P-256 | `vpc/root/push/crypto.py:28` | RFC 8291 prescribes it |
| 1 × mode 0660 | `vpc/root/server.py:64` | root and the user's group, and the uid is checked at each connection |
| 1 × import by name | `vpc/root/jobs.py:230` | the name comes from a file that only root writes, and has to begin with `vpc.` |
| 1 × urllib with a variable | `vpc/common/files/telegram.py:34` | the address is fixed, only tests change it |

`semgrep scan --config p/owasp-top-ten --config p/secrets` on the command line gave no result: it ran out of time once as a whole and once for `vpc/root`, and I
stopped the third try, because the PC was under a load of 26. **So the rules `p/secrets` have not run.** In their place I searched the tree for the forms of
known tokens and private keys: the only matches are in the tests of the masking (`vpc/tests/test_common_mask.py`, `vpc/tests/data/code/secrets.json`) and in pytest's cache of
their names. When I stopped my scan I used a pattern that would also have ended a scan of somebody else with `-j 3`. I saw no sign of one; whoever misses a
semgrep result from about 13:26 should repeat it.

## Not checked

- Against anything real: phone, fingerprint, passkey, Telegram, push services, Traefik, Let's Encrypt, NetworkManager, ufw, girni. No changing command ran.
- Units, rights under `/opt/vpc` and `/etc/vpc`, and the installer: not in the tree yet.
- `vpc/web` beyond the login, the signatures, the fingerprint and the service worker; `vpc/agent/code` (being built) beyond its call of git; `vpc/screen`
  beyond the rule for `hold`; the desktop and device areas.
- The memory of the door under load, and the programs that draw previews of hostile files (ffmpeg, poppler run as the user, with limits but no sandbox).
- The secret rules of semgrep, and semgrep on the parts of `vpc/agent` that are not named above.
- Files that others changed after 13:11.
