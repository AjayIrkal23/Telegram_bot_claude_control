# Virtual PC in Telegram: specification and plan (23 December 2026)

This specification is this folder. Read this file first; it holds what, why, risks, open decisions and the work packages (at the end).

| File | Holds |
|---|---|
| [contracts.md](contracts.md) | every contract: folders and settings files, the link through the server, the browser channel, secrets, root socket, chat socket, **all actions and settings**, streams, files, notices, the internal APIs |
| [security.md](security.md) | threats, doors, keys, rules for every part, checklist before going live |
| [ui-shell.md](ui-shell.md) | design, layout, connecting and unlocking, home, search, common states |
| [ui-overview.md](ui-overview.md), [ui-settings.md](ui-settings.md) | overview, system pages; network, devices, desktop settings |
| [ui-screen.md](ui-screen.md), [ui-terminal-files.md](ui-terminal-files.md), [ui-chat.md](ui-chat.md) | live screen; terminal and files; the Telegram chat side |
| [install.md](install.md), [tests.md](tests.md) | installation, server, release, way back; how it is proven |

Paths in these files are relative to the bot's repository. Build in its newest working copy, `/home/mercy/.cache/bot-next`. The commit, the push and
mercy's installation run from there too; the folder of the running bot, `~/CODE_FILES/Telegram_bot_claude_control`, stays untouched until his word
(install.md 3, step 7). Background reports with trial code and measurements, for builders only (nothing in them overrides this specification):
`/home/mercy/.claude/runs/20261223-virtual-pc/study/` and `research/`.

## 1. In short

Both PCs, **mercy** and **girni**, as a PC inside Telegram: open the app from the bot (or `https://pc.docketrun.in` in any browser) and get, for
each PC: a real terminal (as the user or as root, in any folder), live CPU, memory, disks, GPU and network with a speed test, processes,
services, containers, logs, updates and power, Wi-Fi, Bluetooth, IP and DNS, sound, displays, printers, the desktop's settings (the few that are
left out stand in section 12), files, programs, windows and clipboard, and **every monitor live** with mouse and keyboard, touch on the phone. The
chat keeps its one panel and gains a few buttons (section 7). Cost: one small program on the Docketrun server (no new fee), and GStreamer's network
part from Ubuntu's packages on both PCs (names in install.md 1). A screen that runs through the server costs AWS traffic: about 0.06 USD an hour on
the phone, up to 0.16 on a computer, nothing on the direct path. The first 100 GB a month are free, but for the whole AWS account, and its other apps
use about 70 of them.

## 2. What he asked for (23 December 2026), and where it is built

| # | Request | Where |
|---|---|---|
| 1 | run terminal commands; a real terminal in the bot; as sudo and as user; in folders | P8, P3 (root) |
| 2 | see network usage; speed test; CPU and RAM | P9, P10 |
| 3 | complete access "wherever the Telegram bot is installed" | all packages, both PCs; one more PC is an entry in a list (section 4) |
| 4 | "all the features of my PC", even settings: Wi-Fi, Bluetooth, on and off, change the IP | P10, P11, P3 |
| 5 | restart, enable, disable anything, "do anything I want" (a virtual PC / clone) | P9, P3, contracts 10 |
| 6 | every part of the PC in Telegram, researched, every single thing tested, reviewed and fixed until right | tests.md, the rounds of section 11, P12 |
| 7 | use Telegram's advanced features and the Mini App | P6, P12 |
| 8 | public address on the Docketrun Coolify | P1, install.md 2 |
| 9 | see the monitor or monitors | P5, P7 |
| 10 | from Telegram Web or Desktop: mouse, cursor, keyboard, smoothly | P7, P5 |
| 11 | from the phone: drag on the touch screen moves the mouse | P7 |
| 12 | pixel-perfect, very polished | ui-shell.md (design and done-when), every web package |
| 13 | also `pc.docketrun.in` in a browser without Telegram, unless that makes things worse | P1, P2, P6 (built; security.md 2 says why it does not make things worse) |
| 14 | the chat controls intuitive and premium, no message spam, "use design skills" | already built in the repository (`panel.py`, 90 tests) by the design agent, its rules in `DESIGN.md`; P12 adds to it; it goes live after one word from him (decision 1). The web packages load the design skills too (rules of the plan) |
| 15 | PCs named mercy and girni; choose the PC first | done already; the app and chat keep it |
| 16 | many helpers side by side for study, research, building, review and test, "again" until it is right | study and research are done (21 reports); the waves of the plan and the rounds of section 11 |
| 17 | "don't stop when I sleep", "if the usage finishes, then please start it after 4:30" | section 11, "The work goes on while he sleeps" |

Earlier orders that belong to it and are done already: girni's code folder and root Claude, the two cards at `/start`, the GitHub login in the
chat for both PCs.

## 3. Problem and goals

Today the bot only starts and stops Claude sessions (and logins, and Face Guard). To run a command, look at usage, change Wi-Fi or see the
screen, he has to sit at the PC.

Goals, checkable: every row of section 2 works from a phone and a computer for both PCs; a network, Bluetooth or display change that can cut him
off goes back by itself after 60 s unless he keeps it, and what nobody could undo from afar is refused or says so before it happens; the server
in between cannot read the traffic (until the CAA entry of decision 2 stands, whoever controls it could still pose as a PC); nothing dangerous
happens without the PC saying what will happen; a key press in a terminal echoes within 0.5 s and a click on a direct screen path shows within
150 ms (estimates to measure, not promises).

## 4. How his words are read where they cannot be taken literally

- **"Literally do anything"**: what can be reached from outside is offered, except for the short list in section 12 (about monitor brightness decision 16
  asks him), and dangerous things say their consequence first. What cannot be reached (the picture of GNOME's lock and login screens,
  powering mercy on, mercy after a restart while its disk password is asked, Alt+Tab typed inside Telegram) is shown with the reason. A few buttons
  refuse, because they would lock him out for good, and name the other way: Wi-Fi off for good on mercy while it is the only link (offered for 1, 5
  or 15 minutes), stopping a service or removing a package that carries the link (restarting the service is offered), ending the whole user session
  as a service (Log out is offered), SSH, clock and time zone of girni, and stopping the bot or the virtual PC itself other than with "Turn off
  virtual PC". A root terminal refuses nothing.
- **A locked desktop** cannot be seen, but the app can unlock it on both PCs, and Face Guard on mercy, behind the held button and the PIN. It locks
  again when he leaves: 60 s after his last screen view is closed or hidden, or his phone is gone; at once when his app unlock ends, with Lock everything,
  with Turn off virtual PC, and when the agent starts again. The rule for the code stands once, in contracts 7.
- **"Wherever the Telegram bot is installed"**: today that is mercy and girni. The program takes the PCs from one list; another PC needs an entry
  there, its own key and address at the server, and `install.sh <name>` (install.md 6).
- **"In my Telegram bot"**: the Mini App opened from the bot is the Telegram side of it. The chat itself gets status and safe actions with the new
  panel (decision 1): no button that this release adds to it does anything dangerous, and no PIN is typed into it. What the chat could do before
  stays (decision 14).
- **"pc.docketrun.in … if it makes things worse, don't"**: built, because TLS ends on the PC and a browser gets in only with a code from the PC
  or a number typed with the PIN on his paired phone.
- **"All those messages spam"**: the chat gets a message only for what he has to know or answer (a new device, a browser that asks, wrong PINs, a
  change that went back, changed code; contracts 16). What was done to a PC stands in the app under Activity: every action that changes one leaves a
  line there; only what is done many times a minute (volume, media keys, switching windows) does not.
- **"PIN once every few hours"** (the lead's proposal, not answered yet): the app is stricter than that, because an open computer is a shell on both PCs
  for whoever sits down at it. How long an unlock holds and what asks every time stands in decision 9, which he can change without code.
- **"Test each and every single thing"**: every action has a test of its own (its handler against fakes, or the exact command that root would run),
  a test over the whole registry fails when one has no handler or no test (tests.md 1), every setting is written once against the PC's own list of
  settings, and every area runs end to end in a browser (tests.md 2). What can be put back also runs on the real mercy, its three monitors included, and
  on the real girni as soon as it is installed there with his word. What cannot be tried without him (power, users, packages, Wi-Fi changes, the visible
  effect of most settings) is named in the report and tried with him (tests.md 3, 4).

## 5. What exists today

| Part | Where | Has | Misses |
|---|---|---|---|
| Chat bot | `bot.py`, `panel.py`, `views.py`, `*_ui.py` (python-telegram-bot 21.11.1, 90 tests). One bot, whose service `claude-rc-bot` runs on both PCs; mercy listens to Telegram, girni takes over when mercy is silent (`lead.py`) | one panel for both PCs: Claude projects and sessions, logins, Face Guard (his program on mercy that locks the screens while the camera does not see him) | terminal, figures beyond RAM and CPU, files, settings, screen |
| The bot that runs now | `~/CODE_FILES/Telegram_bot_claude_control` on mercy, its copy on girni | the version before the panel | the panel, and every button of the virtual PC: it takes such a tap and does nothing |
| PC actions | `agent.py` `OPS`, called for girni through ssh by `pcs.py` | JSON actions, login environment (`sessions.in_login_shell`) | everything about the PC itself |
| His PIN | mercy: `~/.config/claude-rc-bot/pin.json`, the scrypt hash that he chose on 23 December (format in contracts 7); girni has none | the hash | anything that reads it: the first one is vpc-root |
| Public address | wildcard DNS `*.docketrun.in` → Docketrun server (Coolify 4.7.13, Traefik 3.7.17) | `pc.docketrun.in` answers 503 | the app and the way to the PCs |
| mercy | Ubuntu 26.04, GNOME 50 Wayland, 3× 1080p, **Wi-Fi only**, disk password at every boot, Bluetooth, sudo askpass | | |
| girni | Ubuntu 22.04, GNOME 42 X11, one real monitor, RTX A5000 + 2× A2, cable; **colleagues work there with the same login**, live programs | | |

Measured tonight: a round trip to the server takes about 180 ms from both PCs (it is in Stockholm), mercy↔girni about 1 ms; mercy's line 72/50
Mbit/s over Wi-Fi, girni's 293/66; 1080p30 H.264 costs about 6 % of a core on mercy (AMD) and 0.07 cores on an idle A2 of girni.

## 6. The way chosen

```mermaid
flowchart LR
  app["Phone or computer<br/>Telegram Mini App or browser"] -- "HTTPS and WebSockets<br/>TLS ends on the PC" --> traefik["Docketrun Traefik<br/>TCP by name, passthrough"]
  traefik --> front["vpc-front (Go)<br/>copies bytes"]
  door["vpc-door (Go)<br/>on each PC"] -- "links it dials itself" --> front
  door --> agent["vpc-agent<br/>user service"]
  agent --> root["vpc-root<br/>root service: PIN, devices, audit, root actions"]
  agent --> screen["vpc-screen<br/>one per watched monitor"]
  app -. "WebRTC, direct when possible" .-> screen
  bot["the Telegram bot"] --> agent
  root --> chat["notices in the chat"]
```

- **Each PC serves the app itself, under a name of its own**: `https://pc.docketrun.in` is mercy, `https://pc-girni.docketrun.in` is girni. The
  server only passes encrypted bytes on by name: whoever controls it can cut the connection, but not read it (decision 2 closes the way to pose as
  a PC). No port is opened on a PC.
- **One page for both PCs**: he uses mercy's page, and it opens its own connection to girni. girni's page is for the time when mercy is off or
  waits at its disk password, and shows girni only, because mercy accepts no page that girni delivers. girni itself has no login on mercy, but its
  shared login can use the Docketrun server, which is a way to mercy until the CAA entry stands (section 9, decision 2).
- The PC decides who may do what: Telegram's signed `init_data` (Ed25519) or a paired browser, a device key, a PIN (or fingerprint, passkey),
  four levels `look`, `use`, `root`, `danger`. The PIN never reaches the user-level agent.
- One registry of actions on the PC is used by the app, search, chat and tests.

### Alternatives considered

- **TLS on the server**: the server could read and change everything.
- **A second encryption layer inside TLS**: duplicates it on every socket and video frame.
- **A ready-made tunnel that routes by name and leaves TLS on the PC (frp)** in place of `vpc-front`: its clients share one token, and each may claim
  any name, so girni's shared login could take mercy's address while mercy is off, unless we write a plugin that checks. It would save only the
  small front, not the door (certificate, page, headers), and open a port of its own on a production server.
- **A Cloudflare tunnel**: Cloudflare would see the plain traffic.
- **MeshCentral, Guacamole, RustDesk, GNOME's RDP**: none shows both running desktops through a door where the PC decides; MeshCentral's server would
  control both PCs.
- **Everything in the chat**: no live screen or keyboard there.

## 7. What he will see

```
Home: both PCs ──► mercy (iris circle M) ──► Overview · Screen · Terminal · Files · Settings (Network, Devices, System, Desktop) · Search
              └─► girni (saffron square G) ─► the same, what girni lacks greyed with the reason
also: Paired devices, Activity, This app
Chat, with the new panel (decision 1), on the page of a PC: Open, Screen, Terminal, Status ─► Speed test, Paired devices, Lock everything,
      Turn off virtual PC
```

- **Paired devices** are the phones and browsers that may control a PC; "Devices" under Settings is the PC's hardware.
- **Lock everything** (in the chat also `/lock`) ends every unlock, screen and terminal view on both PCs and needs no PIN; programs and terminals go on
  running and are there again after the next unlock.
- **Turn off virtual PC** is for one PC: it does there what Lock everything does and then closes its door, so that the app no longer reaches that PC until
  somebody types `sudo vpc on` on it. Here too the app's terminals with what runs in them and the Claude sessions go on, and the other PC stays as it is.

Screens and every state: the `ui-*.md` files.

## 8. Contracts between the parts

All in [contracts.md](contracts.md): §2 folders, settings, test mode, §3 front↔door link, §4 door HTTP, §5 browser channel, §6 sealed secrets and
signed actions, §7 levels, §8 agent↔root, §9 chat↔agent, §10 registry, protected things, topics and settings, §11 changes with a way back, §12
jobs, §13 terminal, §14 screen, §15 files, §16 notices and audit, §17 web core API, §18 agent and root area API, shared file code. A package that
finds a contract wrong stops and reports it; the lead changes contracts.md first.

## 9. Risks

| Risk | Answer |
|---|---|
| **Access**: a lost phone or a stolen Telegram session | in the app, a new device needs a code from a PC or an approval with PIN; PIN lock-outs; Lock everything and device removal in the app and on the PC (`vpc lock`, `sudo vpc remove`), with the new panel also in the chat (decision 1) |
| **The chat itself** (as it is today) | whoever holds his Telegram session can switch a PC's Claude login to an account of their own and then open a project, which is a `bypassPermissions` shell, all without a PIN. This release does not change that; decision 14 |
| **The way through the server** has been proven only on a local copy of its Traefik | the lead tries it on the real one beside the first waves, with a throwaway app; if it fails, install.md 2 names the two other ways, and only the front depends on it |
| **Strangers on the internet** reach the door and, before any login, the agent; both run as the user, who can become root | little for them to work on: Go's TLS and HTTP, one small JSON message, nothing run or read before the device key has been checked. The rest, a hole in Go or aiohttp, is accepted; both are pinned and checked at release (security.md 1, 8) |
| **Whoever controls the Docketrun server**, and that is also **anybody at girni's shared login**, which holds the server's key and a GitHub token with admin rights on this repository | TLS ends on the PC, so they cannot read the traffic. But until the CAA entry stands they can get a certificate for mercy's name and show a page of their own there; it can use the device key of his phone and reads the PIN when he types it, and with that mercy is theirs, with root. The entry closes this (decision 2); until then the app says so. Code that came through GitHub is read before it is installed (install.md 1) |
| **Colleagues on girni itself**, or code already running on a PC | cannot be stopped there, because that account can become root; girni therefore has keys and a PIN of its own; said in the docs |
| **A desktop left open** in the room, after he unlocked it (or Face Guard) from afar | the button says so before, and it locks again when he leaves (section 4, "A locked desktop") |
| Other remote tools on both PCs (Deskflow, RustDesk, AnyDesk, TeamViewer) | outside this app; they stay as they are and are reported to him. Deskflow can take input away from mercy: ui-screen.md 5 brings it back |
| girni's colleagues disturbed | view-only until "Take control", a notice on girni's screen, input held while somebody types; units, containers and processes they depend on need the PIN and name the consequence, also when they only stop along with something else, and the terminal window in which two of their programs run (contracts 10.2); switching the firewall on lists the ports that it closes for others |
| **The link cut** by a change (mercy is on Wi-Fi only) | 60 s way back with NetworkManager checkpoint and a root timer; services that carry the link can be restarted, but not stopped, disabled or masked, and their packages not removed; Wi-Fi off on mercy only for a chosen time |
| **A PC or the server is down** | mercy off: girni's own page and girni's bot serve girni (the phone is connected there once, install.md 3); girni off: its card is grey, mercy works; server off: no page loads, the chat goes on with Claude and, with the new panel, status and lock. A door that ends by itself is started again, and `status` shows when a PC has no link to the server |
| **Load** | figures are read only while watched; screen streams stop when hidden, locked or unacknowledged; at most 4 per PC; no speed test while a screen runs, and the app starts none while the other PC tests the same line |
| **Money** | AWS traffic of screens and downloads through the server (section 1), without a cap; a screen left open stops when it is hidden or locked; no paid service added |
| **Data** | deletes, removals and user deletion need a held button (and PIN where `danger`) and list what goes; closing a terminal ends what runs in it, Lock everything does not; girni empties its trash every 10 minutes (said on the button) |

## 10. What cannot be undone: order, dry run, way back

| Step, in this order | Dry run | Way back |
|---|---|---|
| mercy: `gstreamer1.0-nice`, `gstreamer1.0-plugins-bad`, `gir1.2-gst-plugins-bad-1.0` (done on 23 December, 06:33: 34 packages with what they need, none upgraded or removed) | `apt-get -s` first, stop on any upgrade or removal | `vpc/uninstall.sh` removes exactly what was added (`packages.txt`) |
| the server: a throwaway app that tries the way through (part of the app he approved; install.md 2, "Trial") | its image was tried on mercy | delete it |
| one commit and push of the bot's repository (he allowed it once this is built, reviewed and tested) | diff read before | revert commit |
| new app on the Docketrun server with a TCP router (production; he approved this app) | tested locally with the same Traefik version | stop the app; nothing else depends on it |
| mercy: root service, `/opt/vpc`, units, GNOME extension, menu button of the chat | `install.sh --dry-run` | `vpc/uninstall.sh` |
| mercy's PIN hash moves to a root-only file; the user's copy is deleted | copy and read it first | set a PIN again with `sudo vpc pin` |
| he: mercy's DNS entries (A and CAA), best before he types the PIN in the app for the first time (decision 2) | after mercy's first real certificate | delete the records |
| after his word: the new chat panel on both PCs. First the folder of the running bot is copied to `~/.cache/bot-before`, then the working copy goes over it (its first change) | the bot's tests | `~/.cache/bot-before` goes back, then `./deploy.sh` and `vpc/install.sh` (it takes the chat buttons away again) |
| after his word: girni, the same as mercy (2 packages; `plugins-bad` was there before and stays) | as for mercy | `vpc/uninstall.sh girni` |
| he: girni's DNS entries | after girni's first real certificate | delete the records |

## 11. Release

**The work goes on while he sleeps** ("don't stop when I sleep"). Waves, rounds and the release up to mercy need nothing from him; where he has not
decided, the defaults of section 13 hold. A usage limit only pauses the work: what it cut is started again after the reset ("after 4:30") with the same
run folder, so that nothing finished is built twice. Only this waits for him: the chat panel and girni (decision 1), the DNS entries, connecting his
phone and typing the PIN, one log-out at mercy (GNOME loads the extension for the window list and the clipboard page only at login; until then these two
pages say so), the repository for Coolify's GitHub App if it cannot read it yet (install.md 2), and whatever a permission gate refuses. Never without
him, whatever it costs in time: a change to his live apps, paid services, deleting his data.

First **rounds until one changes nothing**, as he ordered ("again fix everything, review, test"):

1. Every command of tests.md 1 runs, and the checklist of security.md 8.
2. Fresh reviewers read the finished diff side by side, one part each: `security-sentinel` the root service with access and the shared code
   (`vpc/common/**`: levels, protected things, file operations, terminal bridge), the front with the door, and the agent with the chat;
   `santa-reviewer` the screen, the app core, every area package and the installer. The saved workflow `review` does such a round.
3. Every finding is fixed, or it stands in the report with the reason why it stays. If code changed, the next round follows with new reviewers. The
   three security parts are read at least twice.

Then the run on the real mercy (tests.md 3), commit and push, the front on the server, mercy, his DNS entries and his phone, and after one word from
him the chat panel and girni with the run on the real girni. Exact steps and what is approved already: install.md 3. Nothing goes live with an open
serious finding.

## 12. Not in this version

Claude and GitHub logins and sessions inside the app (they stay in the chat); sending or receiving files through the chat (the app uploads
and downloads); TURN or a relay nearer than Stockholm; browser push messages; speed test between the PCs; per-program UDP traffic or speed limits;
monitor brightness (decision 16); TPM unlock of mercy's disk; listening to a microphone; colleagues' notifications; seeing the lock or login screen;
images in the clipboard; anything on the Docketrun server beyond the one app; changes to RustDesk, AnyDesk, Deskflow or the sudo askpass helper.

A few settings only through the live screen: adding a printer, choosing the alert sound, user and password of desktop sharing, installing
languages, language of the login screen, clearing an app's cache, a user's picture.

A third PC is prepared (one list of PCs, install.md 6), but none is set up or tried: his bot runs on two.

## 13. Open decisions (only he can make them; the plan builds on the default)

| # | Question | Default | Otherwise |
|---|---|---|---|
| 1 | One word for the chat and girni: bring the new chat panel to both PCs and install the virtual PC on girni? | prepared, not done: his order covers it, but girni is a live office PC and the production gate wants his word. Until then mercy's **app** works, from the chat's menu button and at `pc.docketrun.in`, but the **chat** has none of the new buttons of section 7, no `/status` and no `/lock`. Locking and removing a device are then done in the app, or on mercy with `vpc lock` and `sudo vpc remove`, which a Claude session there can run for him; messages from the PC carry only buttons that open the app | step 7 of install.md 3 runs |
| 2 | CAA entries at BigRock: mercy's before he types the PIN in the app for the first time? About ten minutes, only he has the login | the release does not wait for them, and the app says that they are missing. **Setting them first is strongly advised**: without them everybody at girni's shared login can take mercy, his own PC, with root (section 9) | two CAA and two A records (install.md 2). Or the keys of the Docketrun server and the GitHub token leave girni's login |
| 3 | New PINs (the present one stands in a chat log) and one for girni | mercy keeps the chosen PIN; girni stays "look only" until he sets one from his phone | he changes them in the app or with `sudo vpc pin`; nothing to build |
| 4 | Keep the sudo askpass helper and `docker` group? Then the PIN does not stop programs already on the PC | keep them; say so | removing them also stops Claude sessions using sudo |
| 5 | mercy after a restart | disk password stays; Restart is offered with the warning | TPM unlock (a change to the PC), or hide Restart |
| 6 | Faster screen from far away | no TURN; direct WebRTC where possible, else through the server (about 0.4 s) | a free Cloudflare TURN key adds a setting |
| 7 | Update the server's Traefik (3.7.17 has a memory hole) | left as it is (production) | update to 3.7.23 |
| 8 | A second "launch bot" only for opening the app | not used (`bot_ids` takes it without code) | he creates it in BotFather; the menu buttons move to it |
| 9 | How often the PIN? He was told "once every few hours" and did not answer. The lead asks it together with decision 1, before his phone is connected | stricter than he was told: a phone with fingerprint stays open 4 hours; every other device until 15 minutes without use, 4 hours at most, and a computer's browser asks for the PIN once a day besides its passkey; what is marked danger (restart, users, packages, girni's network and so on) asks every time | three switches make it "every few hours" everywhere: `idle_minutes: 240`, `danger_minutes: 240` (connecting a device and changing the PIN still ask), `pin_days_computer: 30` |
| 10 | A computer that is not his | "Only for today" offered | removed |
| 11 | girni package updates | allowed behind PIN with the list shown (`updates: allow`) | `list_only` |
| 12 | Hearing mercy's sound with its screen | built, off until tapped | left out |
| 13 | Forward mercy's notifications to the chat | a switch, off | on |
| 14 | The chat's Claude login, GitHub login and Face Guard unlock need no PIN; move them behind the app's PIN? | left as the chat works today (he asked for logins in the bot) | they become `D` actions in the app and leave the chat (one more package after this release). Opening a project stays in the chat without a PIN either way. Only after this change does a project opened from the chat always run on his Claude account, which a stolen Telegram session cannot get into |
| 15 | May the app change girni's address, `eth0` or firewall, and unlock its locked screen? | yes, behind the PIN. What cuts off the app goes back after 60 s. What cuts off others does not: the app goes out through the server, so Keep works although colleagues and mercy's bot no longer reach girni. The sheet says so, and a new address also has to go into `PCS` in the bots' `.env` | those rows are read only and `power.unlock` is refused on girni |
| 16 | May `ddcutil` be installed, so that the app can set the brightness of the monitors? And does he have the login of girni's board controller, the sure way to switch girni on? | no to both: brightness is left out, and girni is switched on by a signal from mercy, which has never been tried while girni was off | each is a small addition after this release |

## 14. Not proven yet (the riskiest first; test before relying on them)

1. TCP passthrough through the real Coolify Traefik (proven on a local Traefik of the same version, not on the server), and whether Coolify may read
   the repository. The lead tries both beside the first waves (install.md 2, "Trial").
2. Real `init_data` from a client, a device key that survives in Telegram's web views, and one fingerprint value for both PCs (no real client was used).
3. Three Mutter capture sessions at once on mercy (if a second one is refused, the view "All monitors" shows one monitor at a time with a switcher),
   unlocking a locked GNOME session, and screen input on girni's real desktop (only on a virtual X server so far): the runs of tests.md 3 try them
   before he does. The shortcut that takes the pointer back from Deskflow (ui-screen.md 5) needs his laptop: tests.md 4.
4. NetworkManager's way back on a real network. First, with him at the PC, change the DNS server, do not tap Keep, and see that it goes back.
5. Touch and phone keyboard feel on his phone; a direct WebRTC path from outside.
6. The signal that switches girni on (it arrives at girni, but nobody has sent it while girni was off).
7. Every action that changes a PC for good or cannot be put back by a test: until he tries it, it has run only against fakes or as a recorded
   command. The run of tests.md 3 prints the list.

## Detailed Implementation Plan

### Rules for every package

- Work in `/home/mercy/.cache/bot-next`. Change only the files of your package; if something else has to change, report it. No commit, no push.
- Contracts are fixed: names, fields, ids, paths. Code against them; test against fakes of the parts that others build.
- Source files at most 250 lines (split by responsibility). Python runs on 3.10 to 3.14 (contracts 1). Plain words in comments.
- New logic comes with tests that fail without it. Every action and topic of your package is called in your tests at least once, against fakes (a root
  verb with `exec: "record"`), and answers in the shape of contracts 10. No test of a package touches a real network setting, Bluetooth, sound,
  display, power, service, package, the tmux server `claude-rc`, or girni. One suite at a time, few workers, nothing left running.
- Decide by capability, session type or `shared`, never by the name of a PC (contracts 1). What needs `gi` runs as a process of its own under
  `/usr/bin/python3`, in the program and in its tests: no venv has `gi`.
- Others work in the same tree at the same time: your tests import your own modules (never the loader over all areas), and web checks use
  `vpc/web/check.sh <your areas>` (from P6), not a build of the whole app. `vpc/.venv` is made once by P0
  (`$(readlink -f .venv/bin/python) -m venv vpc/.venv && vpc/.venv/bin/pip install -q -r vpc/requirements.txt pytest==9.2.0
  cryptography==3.4.8`; 3.4.8 is girni's version) and `vpc/web/node_modules` once by P6; nobody else installs or adds dependencies.
- Look up current library docs (context7) before using a library API you did not check.
- Web packages load the skills `frontend-standards-always-follow` and `frontend-structure-standards` for the code, `frontend-design:frontend-design`
  and `app-screens` for the look, and check their screens with `ui-floor-check`. The direction, colours, type and sizes are fixed in ui-shell.md; the
  design skills are for hierarchy, spacing, wording and states within it.

### Order

Wave 0: P0. Wave 1, side by side: P1, P2, P4, P6. Wave 2, side by side: P3, P5, P7, P8, P9, P10, P11. Wave 3: P12.
After wave 1 the lead runs the walking skeleton `vpc/tests/e2e/test_skeleton.py` (front, door, root in test mode, agent, a WebSocket client):
pair with a code, unlock with a PIN, one `req`. It must pass before wave 2 starts. Beside wave 1 the lead makes the trial on the real server and looks
whether Coolify may read the repository (install.md 2, "Trial"); the building does not wait for either. The three GStreamer packages that P5 needs for
the direct path are on mercy since 23 December (install.md 1, step 2); nothing else is installed before the release.

| P | Title | Builder | Waits for | Risk |
|---|---|---|---|---|
| 0 | Shared code: protocol, registry, protected list, file operations, terminal bridge | Sonnet | — | medium |
| 1 | Front and door (Go) | Opus | — | high |
| 2 | Root service: access, secrets, audit, notices, `vpc` command | Opus | 0 | high |
| 3 | Root actions | Opus | 0, 2 | high |
| 4 | Agent core: channel, sessions, jobs, changes, chat socket | Opus | 0 | high |
| 5 | Screen on the PC | Opus | 0, 4 | high |
| 6 | App core: channel client, connecting and unlocking, shell, design, search | Opus | 0 | high |
| 7 | Screen view in the app | Opus | 6 | high |
| 8 | Terminal and files | Sonnet | 0, 4, 6 | medium |
| 9 | Overview and system | Sonnet | 0, 4, 6 | medium |
| 10 | Network and devices | Sonnet | 0, 4, 6 | medium |
| 11 | Settings and desktop | Sonnet | 0, 4, 6 | medium |
| 12 | Chat, installation, end-to-end | Opus | 1-11 | high |

### P0. Shared code (Sonnet)

- **Goal**: the code every Python part imports, exactly as in contracts 1, 10 and 18; the list of PCs (contracts 2); the file rules of
  ui-terminal-files.md 2 ("Shared code") and contracts 15, once for user and root.
- **Files**: `vpc/__init__.py`, `vpc/pcs.json`, `vpc/pytest.ini` (`[pytest]`, `pythonpath = ..`),
  `vpc/common/{__init__,protocol,registry,protect,ptybridge}.py`,
  `vpc/common/files/**`, `vpc/common/term.tmux.conf`,
  `vpc/common/actions/{__init__,core,system,network,devices,desktop,files,terminal,screen}.py`, `vpc/requirements.txt`,
  `vpc/tests/conftest.py`, `vpc/tests/test_common_*.py`.
- **Others rely on**: `protocol.lp`, `b64u`, `unb64u`, `VpcError(code, msg, extra)`, the codes of contracts 5.5; `registry.load() ->
  dict[id, entry]`, `registry.for_pc(pc, shared) -> list[entry]` (with the levels and texts of that PC, as `ready` carries them),
  `registry.validate(id, args)`, `registry.level_for(id, shared) -> "L"|"U"|"R"|"D"`, `registry.TOPICS`, `registry.PAGES`;
  `protect.check(kind, name, op, pc, also=()) -> None | (level, why)` with `level` `danger` or `refuse`, `protect.stop_map(text)` and
  `protect.check_pid(pid, pc)`; the functions of `vpc.common.files` (contracts 18); `ptybridge.Viewer` (contracts 18; start from
  `study/a3-trials/bridge.py`).
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_common_*.py -q`. Registry: every id of contracts 10.3 exists exactly once with its level,
  `by`, guard, `ask`, `ask_if` and a `panel` of `PAGES`; `log: false` stands on exactly the ids of contracts 16; what can ask has a `before`, and
  `net.wifi.radio` reads "Turn Wi-Fi on …" and "Turn Wi-Fi off …" from one text; unknown keys and wrong types are refused;
  `level_for("net.dns.set", …)` is `R`, on a shared PC `D`. Protected things: every row of the table in contracts 10.2 (NetworkManager: restart is
  `danger`, stop is `refuse`, on both PCs; CVAT is `danger` and `ssh.service` is `refuse` on girni only; `user@1000` and removing `network-manager` are
  `refuse`); from recorded `systemctl show` output `postgresql` on girni is `danger` through `postgresql@16-main`, and `user-runtime-dir@1000`
  `refuse`; `check_pid` on a fake `/proc` with the real titles and the cut kernel names of contracts 10.2 protects the licence app, the data uploader,
  the shell and the terminal server above them and a process in a container of `cvat`, lets another program in such a terminal window go, and answers
  `danger` on a shared PC when Docker is silent. The bridge answers each tmux query once and strips it, stops reading at 128 KiB unacknowledged. The
  file tests of ui-terminal-files.md 3 (shared code).

### P1. Front and door (Opus)

- **Goal**: a browser reaches a PC through a front that cannot read what it passes on (contracts 3, 4; the image as install.md 2 describes it).
- **Files**: `front/**` (with `front/CLAUDE.md`, `front/Dockerfile`, `front/check-image.sh`), `vpc/door/**`. Go, standard library only in the
  front; the door uses `golang.org/x/crypto/acme/autocert`; `toolchain go1.26.12`.
- **Check**: `(cd front && go vet ./... && go test -p 2 ./... && ./check-image.sh) && (cd vpc/door && go vet ./... && go test -p 2 ./...)`.
  `check-image.sh` calls `/healthz` with `wget` inside the built container, as Coolify will. Tests: a wrong front key is refused; a visitor reaches
  the link of its server name; an unknown name is closed; the PROXY line is parsed and optional; TLS passes end to end through front and door
  (test certificate); a WebSocket with a foreign `Origin` gets 403 and one with the right one reaches a fake Unix socket with `X-Vpc-Addr` and
  `Origin` and without the client's `X-Vpc-*`; the CSP differs on `/` and `/tg/` and names the hosts of `pcs`; `SIGHUP` drops links and they come
  back, and the door prints their number each time; `PUT /up/` preflight answered only for allowed origins.

### P2. Root service (Opus)

- **Goal**: who may do what, decided by root-owned code (contracts 5.2, 5.3, 6, 7, 8, 11 guard, 12 jobs, 16; security.md).
- **Files**: `vpc/root/{__init__,main,server,context,store,audit,notices,guard,undo,jobs,cli}.py`, `vpc/root/auth/**`,
  `vpc/root/areas/{__init__,core}.py`, `vpc/tests/test_root_core_*.py`, `vpc/tests/fixtures/**` (WebCrypto signatures, seals and a passkey
  answer made by a Node script).
- **Others rely on**: the socket ops of contracts 8; `rctx` of contracts 18; test mode (contracts 2); `vpc` commands (security.md 7).
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_root_core_*.py -q` and `/usr/bin/python3 -I -B -c "import sys;
  sys.path.insert(0,'.'); import vpc.root.main"`. Tests: the real `init_data` of contracts 7 passes and an HMAC forgery fails; pairing MAC; web
  pairing number equals the Node side, and its limits; after three wrong numbers `web_begin` is refused and a connected browser still gets in, with the
  door closed by him it does not; seal and signed action from WebCrypto verify, replay and alteration fail; the Node side opens the `reply` of an
  enrolled and of a used fingerprint, and the text inside unlocks; an `R` action with a `secret` in its seal needs no PIN there; 20 parallel wrong PINs
  check at most 5; daily PIN of a browser; passkey without user verification refused, and `rp_id` is the host of the page's origin; a browser approved
  after 3 minutes (test clock) gets in with the nonce of its `hello`; `bio_enroll` refused to a device of girni's page, an old token answers
  `wrong_token` and does not count; with `danger_minutes: 240` a second `D` action passes without a proof and `vpc.pair.code` does not, with 0 neither
  does; `admin` with `pair`, `pin` and `on` only from uid 0, `status`, `devices` and `vpc.audit` answer exactly the fields of contracts 8 and 16; 1000
  requests of browsers make one question in the chat, and its button **Check** opens the app on the page where that browser asked; no message for a start
  or a finished action, and with `chat_buttons: false` no `callback_data` in any message; the audit chain verifies, no `text` argument stands in it, and
  a `D` action that the agent runs (`power.unlock`) leaves its `act`; a new `events` connection first gets the pending change and the running jobs;
  unlock lifetimes; `lock_all` kills tokens.

### P3. Root actions (Opus)

- **Goal**: every `by: R` action of contracts 10.3 with the answers written there, the root guards of contracts 11, the `READS` `smart`, `bmc` and
  `terms` (contracts 8), root terminals (ui-terminal-files.md 1) and root files on the shared file code.
- **Files**: `vpc/root/areas/{system,network,files,terminal,devices,desktop}.py`, `vpc/root/verbs/**`, `vpc/tests/test_root_verbs_*.py`. One
  package because every line runs as root and is reviewed as one.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_root_verbs_*.py -q` with `exec: "record"`: the exact argv of each verb (with
  `--` before names, the package commands as contracts 10.3 writes them); a restart planned for 15 minutes later stands in the `change` of a session that
  starts afterwards, also when vpc-root itself was started again in between, and is gone after `power.cancel`; `net.ports`, `net.firewall.status`, the
  reads and `rfiles.*` answer in the shape of the contract; SSIDs never in argv; secrets never in argv or audit; a protected unit through `svc.system`
  answers `need_danger`, stopping NetworkManager or `user@1000` is refused through every action, and so is an apt change whose simulation removes
  `network-manager`; girni refuses SSH and time changes; a network verb writes the pending file, arms the timer and undoes on rollback and at start;
  `firewall.enable` without an SSH rule refused, and `would_close` names a port that listens for others without a rule, not one of Docker's; root file
  paths with `..` refused; `rfiles.search` answers `{job}` and its rows arrive there; an upload that is cut ends with `offset`, one onto a full disk with
  its error; root terminal closes its scope.

### P4. Agent core (Opus)

- **Goal**: the user service that speaks the browser channel and runs areas (contracts 4, 5, 8, 9, 11 (`rev-a`), 12, 15, 18, the topics `devices` and
  `jobs` of 10.4, the audit lines of the agent core of 16); it locks again what the app unlocked (contracts 7); it starts the door again when that ends;
  test mode with `fixtures` (contracts 2).
- **Files**: `vpc/agent/{__init__,main,server,session,dispatch,rootclient,ctl,config,context,env,jobs,changes,relock,transfer,door}.py`,
  `vpc/agent/areas/{__init__,core}.py`, `vpc/tests/test_agent_core_*.py`, `vpc/tests/e2e/{stack.py,test_skeleton.py}`. aiohttp on the Unix
  socket; area modules loaded by `pkgutil`; the door started as a child with its stdin held.
- **Others rely on**: `ctx`, `local_ctx`, `Topic`, `Stream`, `SOCKETS`, `ticket`, `transfer` (contracts 18); `ctl.sock` commands (contracts 9).
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_agent_core_*.py -q` and the girni-Python run of tests.md 1. Tests with a fake root
  and a WebSocket client: handshake (`Origin` handed on, `caps` merged from two fake areas), refusals and close codes; 8 KiB before auth; a browser
  waiting for its number is not cut after 10 s, and a client that answers no ping is closed after 30 s; `R`/`D` through `req` answers `need_signed`; a `U`
  action asks `check` and answers `locked`, and so does a `U` topic; subscribe, pause, unsubscribe; `status` with nobody subscribed calls `read` once;
  `settings.set`, `svc.user`, `files.delete` and a finished upload leave a `use` line, `files.list` and `sound.volume` none; a killed door is started
  again, and `status` says `links: 0` until it has links; a ticket works once; upload resumes; download token once; a root ticket on `/ws/term` carries
  frames both ways through `term_attach`, and a root download and a resumed root upload arrive whole through `stream`, an error of its end too; agent
  `rev-a` restores after 60 s (test clock) and at start, is kept from the socket that was open before it, and then runs its `keep`. **Locking again**
  (contracts 7), with a fake screen area: after `power.unlock` with `changed: true` the fake `power.lock` runs 60 s after the last stream was closed or
  paused, not when a stream runs again in time, at once at the end of the app unlock, on `lock_all` and on `off`, at the next start, and never when
  nothing was changed; while a stream runs, the handler of `guard.unlock` is called again a minute before its `until`. After `off` no browser socket and
  no door is left, and a terminal of the app and a job still run.

### P5. Screen on the PC (Opus)

- **Goal**: ui-screen.md 5 and contracts 14 on both PCs, the topic `monitors`, and the audit lines `screen_open`, `screen_close` and `listen`.
- **Files**: `vpc/screen/{__init__,main,mutter,x11,xlib,encode,rtc,input,keymap,clipboard,presence,frames}.py`, `vpc/agent/areas/screen.py`,
  `vpc/tests/test_screen_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_screen_*.py -q -rs` (with `VPC_XVFB` as ui-screen.md 6 says) and `/usr/bin/python3 -I -B -c
  "import sys; sys.path.insert(0,'.'); import vpc.screen.main"`. On mercy no test may be skipped, else girni's half or the direct path stays untried.
  Assertions: ui-screen.md 6.

### P6. App core (Opus)

- **Goal**: the shell every area plugs into: channel client, both doors (pair by code and by number, girni's own page, passkey, fingerprint, PIN
  pad), Home, Paired devices, Activity, This app, search, confirm/hold, change bar, the `ask` sheet, `QuickGrid`, `SettingRows`, states, design
  system, PWA (ui-shell.md; contracts 5-7, 10.5, 11, 17).
- **Files**: `vpc/web/{package.json,package-lock.json,vite.config.ts,vitest.config.ts,tsconfig.json,index.html,tg/index.html,check.sh}`,
  `vpc/web/public/**` (icons, fonts via npm, `vendor/telegram-web-app.js`, `sw.js`, manifest, `offline.html`), `vpc/web/src/{main.tsx,
  styles/**,core/**}`. Pinned: react 19.3.1, react-dom 19.3.1, @types/react 19.3.4, @types/react-dom 19.3.0, vite 8.4.5,
  @vitejs/plugin-react 6.4.0, typescript 5.9.3, vitest 5.1.2, @testing-library/react 16.3.3, @testing-library/dom 10.4.2, jsdom 31.3.0,
  @playwright/test 1.66.1, uplot 1.6.32, qrcode-generator 2.0.4, @tabler/icons-react 3.61.0,
  @fontsource-variable/atkinson-hyperlegible-next and -mono 5.3.1, @fontsource/cascadia-mono 5.3.1, and the xterm packages of
  ui-terminal-files.md (so that no other package adds a dependency).
- **Others rely on**: exactly the exports of contracts 17 (also `QrCode`, a component that draws one from a string), `core/testing.tsx`, and
  `check.sh <area>…` (type check of the core plus those areas through a temporary tsconfig, then their vitest, `--maxWorkers=2`).
- **Check**: `cd vpc/web && npm ci && npx tsc --noEmit && npx vitest run --maxWorkers=2 && npm run build`. Tests with a fake PC: pairing MAC, web
  number, seal and signature are checked by a small Python script of the test (`vpc/.venv`, `vpc.common.protocol`), which also seals the `reply` that the
  app has to open; `useAct` runs confirm, PIN and change bar, and on `need_danger` offers the protected action; Keep goes over a new socket for a change
  with `net: true` and over the present one for every other; a `count` that arrives with a new session shows Cancel; girni's offline card has [Switch on]
  only while another PC names it in `caps.wake`; `net.wifi.radio` asks for off and not for on, on a shared PC for both, and its texts name the right one;
  `useAct` of a job resolves with its id and shows no "Done."; with `danger_minutes` above 0 the PIN sheet comes only on `need_pin`; a fake
  `BiometricManager` with one place: enrolling girni keeps mercy's token, unlocking with one changes only that one, a `D` action changes none,
  `wrong_token` shows the keypad, girni's page offers no fingerprint; Paired devices and Activity draw the answers of contracts 8 and 16, and girni's
  card says "Set up" until a phone with the `origin` of its page is there; `QuickGrid` orders the parts of two fake areas and Home shows those meant for
  that PC; `SettingRows` draws every kind, greys `absent`, runs a row's `act`; an `ask` opens its sheet on any page, answers with `bt.answer` and closes
  on `done`; the sentence about the certificate shows only while `caa` is false; search order, and a hit on an action or a row opens the page of its
  `panel`; the Telegram bottom-button handler registered once; a name `<img…>` renders as text. Done-when of ui-shell.md 11.

### P7. Screen view (Opus)

- **Goal**: ui-screen.md 1-4 and contracts 14 in the app.
- **Files**: `vpc/web/src/areas/screen/**`.
- **Check**: `vpc/web/check.sh screen`. Tests: every gesture row in both modes; coordinates with letterboxing and zoom; wheel units; key
  latching; `release` on blur, `release` and `pause` on hide, `resume` on return; ack after draw; decoder rebuilt on error with `keyframe`; WebRTC falls
  back after 4 s.

### P8. Terminal and files (Sonnet)

- **Goal**: ui-terminal-files.md (user side on the shared file code; the same pages "As root" through P3's `rfiles.*` and `term.root.*`).
- **Files**: `vpc/agent/areas/{terminal,files}.py`, `vpc/agent/term/**`, `vpc/agent/files/**` (trash, previews), `sessions.py` (only: move the
  environment part of `in_login_shell` into `login_env() -> dict`, same result), `vpc/web/src/areas/{terminal,files}/**`,
  `vpc/tests/test_term_*.py`, `vpc/tests/test_files_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_term_*.py vpc/tests/test_files_*.py -q && .venv/bin/python -m pytest -q
  test_core.py && vpc/web/check.sh terminal files`. Assertions: ui-terminal-files.md 3.

### P9. Overview and system (Sonnet)

- **Goal**: ui-overview.md (agent side and app), with the quick switches Power mode, Screens off and Lock; also `pm2.op` and `power.wake`.
- **Files**: `vpc/agent/areas/system.py`, `vpc/agent/system/**`, `vpc/web/src/areas/{overview,system}/**`, `vpc/tests/test_system_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_system_*.py -q && vpc/web/check.sh overview system`. Assertions: ui-overview.md 4.

### P10. Network and devices (Sonnet)

- **Goal**: ui-settings.md 1-2 (agent side and app), with the record of the traffic and the quick switches Wi-Fi, Bluetooth and Sound; guarded changes go
  to P3.
- **Files**: `vpc/agent/areas/{network,devices}.py`, `vpc/agent/network/**`, `vpc/agent/devices/**`, `vpc/web/src/areas/{network,devices}/**`,
  `vpc/tests/test_net_*.py`, `vpc/tests/test_dev_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_net_*.py vpc/tests/test_dev_*.py -q && vpc/web/check.sh network devices`.
  Assertions: ui-settings.md 4.

### P11. Settings and desktop (Sonnet)

- **Goal**: ui-settings.md 3 (rows of contracts 10.5, displays that also hold after the next login, apps with their permissions, windows, clipboard,
  notifications, Face Guard, `sys.sharing`), the quick switches Night light and Do not disturb, the GNOME extension (for mercy only).
- **Files**: `vpc/agent/areas/{settings,desktop,settings_rows}.py`, `vpc/agent/desktop/**`, `vpc/agent/helpers/**`, `vpc/extension/**`,
  `vpc/web/src/areas/desktop/**`, `vpc/tests/test_settings_*.py`, `vpc/tests/test_desktop_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_settings_*.py vpc/tests/test_desktop_*.py -q && vpc/web/check.sh desktop`.
  Assertions: ui-settings.md 4; the extension tried in a headless GNOME Shell (list, activate, close, clipboard).

### P12. Chat, installation, end-to-end (Opus)

- **Goal**: ui-chat.md, install.md, the test over the whole registry (tests.md 1), the end-to-end run (tests.md 2) and the run on a real PC (tests.md 3).
  At its end all packages work together: every command of tests.md 1 and every scenario of tests.md 2 is green. For the new chat pages it follows
  `DESIGN.md` and loads `frontend-design:frontend-design`.
- **Files**: `bot.py`, `lead.py`, `views.py`, `home_ui.py`, `agent.py`, `fakechat.py`, `conftest.py`, `vpc_ui.py`, `vpc_views.py`,
  `test_vpc_ui.py`, `pytest.ini`, `.gitignore`, `CLAUDE.md`, `DESIGN.md`, `vpc/CLAUDE.md`, `vpc/install.sh`, `vpc/uninstall.sh`,
  `vpc/systemd/**`, `vpc/tests/test_whole.py`, `vpc/tests/e2e/**` (goes on from P4), `vpc/tests/real/**` (`test_reading.py`, `test_put_back.py`,
  `root_run.py`), `vpc/web/e2e/**`, `vpc/web/playwright.config.ts`.
- **Check**: every command of tests.md 1 in order, then `VPC_REAL=1 vpc/.venv/bin/python -m pytest vpc/tests/real/test_reading.py -q` (it only looks, also
  at mercy's three monitors), then `vpc/install.sh --dry-run`. All green; every scenario of tests.md 2 passes; screenshots saved; `ss -ltnp` unchanged
  after the run. The lead runs the whole of `vpc/tests/real` on mercy after the last review round, and on girni after its installation.
