# Docketrun Assist, the virtual PC in Telegram: specification and plan (23 December 2026)

This specification is this folder. Read this file first; it holds what, why, risks, open decisions and the work packages (at the end).

| File | Holds |
|---|---|
| [contracts.md](contracts.md) | every contract: folders and settings files, the link through the server, the browser channel, secrets, root socket, chat socket, **all actions and settings**, streams, files, notices, the internal APIs |
| [security.md](security.md) | threats, doors, keys, rules for every part, checklist before going live |
| [ui-shell.md](ui-shell.md) | design, layout, connecting and unlocking, home, search, common states, the app of its own: installing, new versions, notifications |
| [ui-overview.md](ui-overview.md), [ui-settings.md](ui-settings.md) | overview, system pages; network, devices, desktop settings |
| [ui-screen.md](ui-screen.md), [ui-terminal-files.md](ui-terminal-files.md), [ui-chat.md](ui-chat.md) | live screen; terminal and files; the Telegram chat side |
| [ui-code.md](ui-code.md) | the editor with the project's tree, search and git, and the terminal beside it |
| [ui-claude.md](ui-claude.md), [ui-transfer.md](ui-transfer.md) | Claude's projects, sessions and logins in the app; files in both directions, in the app and in the chat |
| [install.md](install.md), [tests.md](tests.md), [test-machines.md](test-machines.md), [visual-check.md](visual-check.md) | installation, server, release, way back; how it is proven; every function for real on every Ubuntu; every control pressed and every picture looked at |

Paths in these files are relative to the bot's repository. Build in its working copy `/home/mercy/.cache/bot-next`, from which the commit, the push
and mercy's installation run too. The bot itself runs from `~/CODE_FILES/Telegram_bot_claude_control`; that folder changes only at the release, except
for repairs of the running bot, which the lead carries over into the working copy (install.md 3). Background reports with trial code and measurements,
for builders only (nothing in them overrides this specification): `/home/mercy/.claude/runs/20261223-virtual-pc/study/` and `research/`.

## 1. In short

Both PCs, **mercy** and **girni**, as a PC inside Telegram (mercy with this release, girni as soon as he has said yes to installing it there, decision
1): open the app from the bot (or `https://pc.docketrun.in` in any browser) and get, for each PC: a real terminal (as the user or as root, in any
folder), live CPU, memory, disks, GPU and network with a speed test, processes, services, containers, logs, updates and power, Wi-Fi, Bluetooth, IP
and DNS, sound, displays, printers, a picture from the camera (mercy), the desktop's settings (the few that are left out stand in section 12), files,
programs, windows and clipboard, and **every monitor live** with mouse and keyboard, touch on the phone. The same address installs as an app of its own on
the phone and the computer, tells him when there is a new version, and sends notifications also when it is closed. The chat keeps its one panel and gains a few
buttons (section 7). Cost: one small program on the Docketrun server (no new fee), and GStreamer's network part from Ubuntu's packages on both PCs
(names in install.md 1). A screen that runs through the server costs AWS traffic: about 0.06 USD an hour on the phone, up to 0.16 on a computer,
nothing on the direct path. The first 100 GB a month are free, but for the whole AWS account, and its other apps use about 70 of them.

## 2. What he asked for (23 December 2026), and where it is built

| # | Request | Where |
|---|---|---|
| 1 | run terminal commands; a real terminal in the bot; as sudo and as user; in folders | P8, P3 (root) |
| 2 | see network usage; speed test; CPU and RAM | P9, P10 |
| 3 | complete access "wherever the Telegram bot is installed" | all packages are built for both PCs; mercy is installed with the release, girni after one word from him (decision 1); one more PC is an entry in a list (section 4) |
| 4 | "all the features of my PC", even settings: Wi-Fi, Bluetooth, on and off, change the IP | P10, P11, P3 |
| 5 | restart, enable, disable anything, "do anything I want" (a virtual PC / clone) | P9, P3, contracts 10 |
| 6 | every part of the PC in Telegram, researched, every single thing tested, reviewed and fixed until right | all pages (the camera: P10); tests.md, the rounds of section 11, P12 |
| 7 | use Telegram's advanced features and the Mini App | P6, P12 |
| 8 | public address on the Docketrun Coolify | P1, install.md 2 |
| 9 | see the monitor or monitors | P5, P7 |
| 10 | from Telegram Web or Desktop: mouse, cursor, keyboard, smoothly | P7, P5 |
| 11 | from the phone: drag on the touch screen moves the mouse | P7 |
| 12 | pixel-perfect, very polished | ui-shell.md (design and done-when), every web package |
| 13 | also `pc.docketrun.in` in a browser without Telegram, unless that makes things worse | P1, P2, P6 (built; security.md 2 says why it does not make things worse) |
| 14 | the chat controls intuitive and premium, no message spam, "use design skills" | done: the panel (`panel.py`, rules in `DESIGN.md`) runs on both PCs since 23 December, 06:57. P12 adds the buttons of the virtual PC, which go live on mercy with this release. The web packages load the design skills too (rules of the plan) |
| 15 | PCs named mercy and girni; choose the PC first | done already; the app and chat keep it |
| 16 | many helpers side by side for study, research, building, review and test, "again" until it is right | study and research are done (21 reports); then as many builders at once as the memory takes (6 at most), because the packages build on each other, and the rounds of section 11 |
| 17 | "don't stop when I sleep", "if the usage finishes, then please start it after 4:30" | section 11, "The work goes on while he sleeps" |
| 18 | (07:54) "my own PWA" at "the same URL", "all the same options as available in Telegram", so that "I can either open in Telegram or I can open the PW app directly", "directly install it in my mobile", "with APK" | P13 (installing), P6 and the area packages (it is the same app), P14 (projects, sessions and logins of the chat, ui-claude.md); the APK: section 4 |
| 19 | "the new update dialog, and check for constant new updates" | P13, P12 (installer with the way back); ui-shell.md 10.3 |
| 20 | "make sure to even put notifications in it", "notification workers" | P13; contracts 19, ui-shell.md 10.5 |
| 21 | (08:04) "in the URL as well, I want all the same features, and in the Telegram as well" | the same app in both, P14; the table in ui-claude.md names what stands where |
| 22 | (08:04) "the installer to be exe", "support both Windows and Ubuntu", tested end to end on both; a Windows PC controlled like mercy ("A") | not in this version, but next: a `.deb` for Ubuntu, then Windows with a specification of its own (`spec-windows/`). Nothing here waits for it |
| 23 | (08:15) "name the app as docketrun assist" | contracts 1; every package, the texts of the present builders are listed for them |
| 24 | (08:21) deploy, then test "each and every feature … very detailed", "supported for all the Ubuntu PCs versions", later the same for Windows | P18, P19, [test-machines.md](test-machines.md) |
| 25 | (08:23) "a proper neat UI/UX design … use Opus for the design", a logo drawn in code | the logo: his choice of 08:35, "1", The switch; the rest: row 30 |
| 26 | (08:23) "very, very perfectly mobile responsive" | ui-shell.md 2.1, a check of every web package, and tests.md 2 |
| 27 | (08:23) file transfer "in the Telegram bot and the web app PWA and mobile PWA", sending and receiving, several files | P15 (app), P16 (chat), P8 (Files tab); ui-transfer.md |
| 28 | (08:24) "straight fully working production app"; "each and every software feature should be working … perfectly for Ubuntu and Windows", tested "very properly and detailedly" | section 11, P18, P19 for Ubuntu; Windows as in row 22 |
| 29 | (09:04) "drag up and down the mouse area … selecting the edges to make it adjustable" | P7, ui-screen.md 2 |
| 30 | (09:04) "very non-professional, and I don't like the theme … more professional, proper, and very neat … refer online … make the UI transparent" | a new design in `design2/` after a look at other software; he chooses the direction, P6 takes it over, P17 carries it over every page |
| 31 | (09:05) "very bad and very weak for coding, not professional" | a real editor with the terminal beside it: P20, [ui-code.md](ui-code.md); the terminal as a place to work: P8, ui-terminal-files.md 1 |
| 32 | (09:06) "for Windows version, it should be PowerShell … all the other features related should be Windows related" | contracts 24 keeps words, keys, paths and pages apart by system now; the rest in the Windows specification |
| 33 | (13:59) "username and password based authentication … when I access the web via URL, it should first ask me for login … show me my PCs" | P21, contracts 25, ui-shell.md 4.4 |
| 34 | (13:59) "whole visual QA for all the features, each and every … button, input, page, section, component", on the phone, the web and in Telegram | P22, [visual-check.md](visual-check.md), and once more after P19 |

Earlier orders that belong to it and are done already: girni's code folder and root Claude, the two cards at `/start`, the GitHub login in the
chat for both PCs.

## 3. Problem and goals

Today the bot only starts and stops Claude sessions (and logins, and Face Guard). To run a command, look at usage, change Wi-Fi or see the
screen, he has to sit at the PC.

Goals, checkable: every row of section 2 works from a phone and a computer for mercy, and for girni once it is installed there; a network, Bluetooth
or display change that can cut him off goes back by itself after 60 s unless he keeps it, and what nobody could undo from afar is refused or says so
before it happens; the server in between cannot read the traffic (until the CAA entry of decision 2 stands, whoever controls it could still pose as a
PC); nothing dangerous happens without the PC saying what will happen; a key press in a terminal echoes within 0.5 s and a click on a direct screen
path shows within 150 ms (estimates to measure, not promises).

## 4. How his words are read where they cannot be taken literally

- **"Literally do anything"**: what can be reached from outside is offered, except for the short list in section 12 (about monitor brightness decision 16
  asks him), and dangerous things say their consequence first. What cannot be reached (the picture of GNOME's lock and login screens,
  powering mercy on, mercy after a restart while its disk password is asked, Alt+Tab typed inside Telegram) is shown with the reason. A few buttons
  refuse, because they would lock him out for good, and name the other way: Wi-Fi off for good on mercy while it is the only link (offered for 1, 5
  or 15 minutes), stopping a service or removing a package that carries the link (restarting the service is offered), ending the whole user session
  as a service (Log out is offered), SSH, clock and time zone of girni, and stopping the bot or the app's own services other than with "Turn
  off Docketrun Assist". A root terminal refuses nothing.
- **A locked desktop** cannot be seen, but the app can unlock it on both PCs, and Face Guard on mercy, behind the held button and the PIN. It locks
  again when he leaves: 60 s after his last screen view is closed or hidden, or his phone is gone; at once when his app unlock ends, with Lock everything,
  with Turn off Docketrun Assist, and when the agent starts again. The rule for the code stands once, in contracts 7.
- **After a restart or a log-out** the app opens again before anybody has logged in (mercy: once its disk password is typed), because its services
  start with the PC and need no login. After a restart both PCs also log in by themselves. After Log out they wait at the login screen: screen,
  windows and desktop settings stay away until somebody logs in at the PC or it is restarted, and the question before Log out says so.
- **"Wherever the Telegram bot is installed"**: today that is mercy and girni. The program takes the PCs from one list; another PC needs an entry
  there, its own key and address at the server, and `install.sh <name>` (install.md 6).
- **"In my Telegram bot"**: the Mini App opened from the bot is the Telegram side of it. The chat itself gets status and a few buttons that only look
  or take access away, and no PIN is typed into it. Turning a virtual PC off and removing a device ask first and name the way back (ui-chat.md). What
  the chat could do before stays (decision 14).
- **"My own PWA with APK"**: Chrome on Android makes the APK itself when he taps Install. What a file of his own would add, and why it is left out, stands in
  ui-shell.md 10.1.
- **"All the same options as available in Telegram"**: the installed app is the Mini App, so everything that opens in Telegram's window is in it, with three
  differences that ui-shell.md 10 names. What the chat itself does (Claude's projects and sessions, the Claude and GitHub logins, Face Guard) stands in the app too
  (ui-claude.md), done by the bot's own functions. The chat keeps all of it.
- **"File transfer everywhere"**: into a PC always; out of a PC through the chat only with his yes in the app, because whoever holds only his Telegram session must not get at his files
  (contracts 22.5). The chat takes 20 MB a file in and 50 MB out, Telegram's limits for bots; larger ones go with the app.
- **"Very weak for coding"**: he is right, a text field with line numbers is no editor. Now: CodeMirror 6 with his languages, tabs, the project's tree, search, what git says, and the terminal of the same project beside it; the terminal itself with tabs,
  two side by side, find, his key row and commands. Where Claude or the terminal does something better (commits, replacing everywhere), there is no button for it (section 12).
- **"For Windows version, it should be PowerShell"**: a PC says which system it has, and words, keys, paths and pages follow it (contracts 24). All else of Windows waits for its own specification.
- **"Username and password"**: they show all his PCs, as Telegram does before the unlock. Whoever has them alone can look, not control: the first control from a new browser is confirmed once on the phone, because a page that only looks like ours gets everything that he types, the PIN too (contracts 25.4;
  decision 17 can change it). The account lies on mercy alone, so that nobody with girni's login can work on it.
- **"All the Ubuntu PCs versions"**: 22.04, 24.04, 26.04 and 26.10, those that Ubuntu still supports and that the code can run on (test-machines.md 1).
- **"Check for constant new updates"**: at every start, connection and return to the front, and every 10 minutes. The app never reloads by itself: a terminal, a
  screen, an upload or a change that waits would break, so he taps, or nothing happens.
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
| Chat bot | `bot.py`, `panel.py`, `views.py`, `*_ui.py` (python-telegram-bot 21.11.1). One bot, whose service `claude-rc-bot` runs on both PCs; mercy listens to Telegram, girni takes over when mercy is silent (`lead.py`) | one panel for both PCs: Claude projects and sessions, logins, Face Guard (his program on mercy that locks the screens while the camera does not see him) | terminal, figures beyond RAM and CPU, files, settings, screen |
| The bot that runs now | `~/CODE_FILES/Telegram_bot_claude_control` on mercy, its copy on girni; the bot before the panel lies in `~/.cache/bot-before` and stays there | the panel, since 23 December, 06:57, in the state of the working copy; both are in no commit yet | every button of the virtual PC |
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
- **The same page is the installed app.** Its service worker keeps no page and no script, only the page "mercy does not answer", so nobody is kept on an old
  or broken version. Notifications go from vpc-root straight to the push service of the browser's maker, encrypted for this one browser; the agent only
  watches jobs, disks and the other PC and reports to vpc-root.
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
- **MeshCentral, Guacamole, RustDesk, GNOME's RDP**: none shows both running desktops while the PC decides who gets in; MeshCentral's server would
  control both PCs.
- **Everything in the chat**: no live screen or keyboard there.
- **An APK of our own** (a shell around the page): the same page in the same Chrome, and a key, a file and a registration to look after (ui-shell.md 10.1).
- **Notifications through Firebase, OneSignal or an ntfy server**: an account, a third party or one more service, for what a hundred lines on the PC do.
- **The agent sends the notifications**: then every program of the user, on girni every colleague, holds the key. **A process of its own**: safer against a hole
  in the sending code, but it needs a second user, unit and socket for a request that vpc-root makes to Telegram already; the short list of allowed
  addresses does the same for less.
- **One push key for both PCs**, because a page can hold only one subscription for each registration: girni could then send in mercy's name. A registration
  for each PC avoids it (tried).

## 7. What he will see

```
Home: both PCs ──► mercy (iris circle M) ──► Overview · Screen · Terminal · Files · Settings (Network, Devices, System, Desktop) · Search
              └─► girni (saffron square G) ─► the same, what girni lacks greyed with the reason
also: Claude (projects, sessions, logins), Code (editor, search, git, terminal beside it), Transfers, Paired devices, Activity, This app (install · new version · notifications on this device · quiet hours)
Chat: send files to it, it asks where to; on the page of a PC: Open, Screen, Terminal, Status ─► Speed test, Paired devices, Files, Lock everything,
      Turn off Docketrun Assist
```

- **Its name is Docketrun Assist**, "Assist" under the icon and on the menu button of the chat. In this specification "virtual PC" goes on meaning the whole program,
  and its inner names stay (contracts 1).
- **Code**: a tap on a file, on [Code] at a project of Claude, or on a path in the terminal opens the editor, on the phone one tap away from the terminal, on the computer beside it. When Claude changes an open file, he sees it at once, and nobody's text is lost.
- **Paired devices** are the phones and browsers that may control a PC; "Devices" under Settings is the PC's hardware.
- **Lock everything** (in the chat also `/lock`) ends every unlock, screen and terminal view on both PCs and needs no PIN; programs and terminals go on
  running and are there again after the next unlock.
- **The app of its own**: icon, full screen, shortcuts to screen, terminal and each PC, a dialog "New version of Docketrun Assist" with what is new, and notifications: somebody
  wants in, a change went back, a long job has ended, a disk is nearly full, the other PC does not answer. While a phone gets them, the chat stays quiet: the same
  messages stand there, without a sound.
- **Turn off Docketrun Assist** is for one PC: it does there what Lock everything does and then closes its door, so that the app no longer reaches that PC
  until `sudo vpc on` is typed on it, by somebody there or by a Claude session that he starts from the chat. The app's terminals with what runs in
  them and the Claude sessions go on. The other PC goes on too, but mercy's page is off with mercy: girni then opens on its own page, to which the
  chat's buttons and the menu button lead as long as mercy is off. The questions in the app and the chat say this.

Screens and every state: the `ui-*.md` files.

## 8. Contracts between the parts

All in [contracts.md](contracts.md): §2 folders, settings, test mode, §3 front↔door link, §4 door HTTP, §5 browser channel, §6 sealed secrets and
signed actions, §7 levels, §8 agent↔root, §9 chat↔agent, §10 registry, protected things, topics and settings, §11 changes with a way back, §12
jobs, §13 terminal, §14 screen, §15 files, §16 notices and audit, §17 web core API, §18 agent and root area API, shared file code, §19 notifications on a
device, §20 the installed app and its versions, §21 Claude and GitHub, §22 files in both directions. A package that
finds a contract wrong stops and reports it; the lead changes contracts.md first.

## 9. Risks

| Risk | Answer |
|---|---|
| **Access**: a lost phone or a stolen Telegram session | in the app, a new device needs a code from a PC or an approval with PIN; PIN lock-outs; Lock everything and device removal in the app, in the chat and on the PC (`vpc lock`, `sudo vpc remove`) |
| **The chat itself** (as it is today) | whoever holds his Telegram session can switch a PC's Claude login to an account of their own and then open a project, which is a `bypassPermissions` shell, all without a PIN. This release does not change that; decision 14. New is that the same person, or a wrong tap that is confirmed, can remove his devices and turn a virtual PC off. Accepted, because it only takes access away: he comes back with a code from `sudo vpc pair` or with `sudo vpc on`, which a Claude session on that PC can run |
| **The way through the server** has been proven only on a local copy of its Traefik | the lead tries it on the real one beside the first waves, with a throwaway app (he said yes to that); if it fails, install.md 2 names the two other ways, and only the front depends on it |
| **Strangers on the internet** reach the door and, before any login, the agent; both run as the user, who can become root | little for them to work on: Go's TLS and HTTP and five small messages (`auth`, `pair`, `web_begin`, `web_reveal`, `web_resume`), which go on to vpc-root, a root service, and are only checked there. `web_begin` makes the bot ask him in the chat; after two questions that he does not answer, new browsers may not ask for a while, connected ones get in as always. The rest, a hole in Go, in aiohttp or in how vpc-root reads these five messages, is accepted: versions are pinned and checked at release, and the security round tries exactly these messages with broken input (security.md 1, 8) |
| **Whoever controls the Docketrun server**, and that is also **anybody at girni's shared login**, which holds the server's key and a GitHub token with admin rights on this repository | TLS ends on the PC, so they cannot read the traffic. But until the CAA entry stands they can get a certificate for mercy's name and show a page of their own there; it can use the device key of his phone and reads the PIN when he types it, and with that mercy is theirs, with root. The entry closes this, because it names the PC's own account at Let's Encrypt (`accounturi`): nobody else gets a certificate for that name. One without the account does not count for the app, which until then says so for each PC (decision 2). Code that came through GitHub is read before it is installed (install.md 1) |
| **Colleagues on girni itself**, or code already running on a PC | cannot be stopped there, because that account can become root; girni therefore has keys and a PIN of its own; said in the docs |
| **A desktop left open** in the room, after he unlocked it (or Face Guard) from afar | the button says so before, and it locks again when he leaves (section 4, "A locked desktop") |
| Other remote tools on both PCs (Deskflow, RustDesk, AnyDesk, TeamViewer) | outside this app; they stay as they are and are reported to him. Deskflow can take input away from mercy: ui-screen.md 5 brings it back |
| girni's colleagues disturbed | view-only until "Take control", a question before "Lock" and "Screens off" that says when the desk was last used, a notice on girni's screen, input held while somebody types; units, containers and processes they depend on need the PIN and name the consequence, also when they only stop along with something else, and the terminal window in which two of their programs run (contracts 10.2); switching the firewall on lists the ports that it closes for others |
| **The link cut** by a change (mercy is on Wi-Fi only) | 60 s way back with NetworkManager checkpoint and a root timer; services that carry the link can be restarted, but not stopped, disabled or masked, and their packages not removed; Wi-Fi off on mercy only for a chosen time |
| **A PC or the server is down** | mercy off: girni's own page and girni's bot serve girni (the phone is connected there once, install.md 3), and that page also when only mercy's virtual PC is off or has no link; girni off: its card is grey, mercy works; server off: no page loads, the chat goes on with Claude, status and lock. A door that ends by itself is started again, and `status` shows when a PC has no link to the server |
| **vpc-root calls addresses that a browser named** | only the four known push services, checked twice, over checked TLS, no redirect; one paired and unlocked device can store one address, and only by a signed and sealed action (contracts 19.4) |
| **A notice is missed**, because the phone took it and does not show it (switched off in Android, battery saving) | the message stands in the chat in any case; only a phone that used the app within 14 days silences it; every kind has a switch, and the test shows at once whether it arrives |
| **A broken new version locks him out** | the installer looks whether the page starts and goes back by itself, one version is kept; the page shows a plain text with the ways out when it does not start; girni's page, the chat and Claude sessions do not depend on it |
| **A forged page stays in the browser** as a service worker, also after the CAA entry stands | mercy's entry before the phone is connected (decision 2); security.md 1 says how to get rid of it |
| **Files through the chat** | in: one folder until he allows another in the app, never over a file, nothing is opened or run; out: only from the unlocked app or with a yes there that ends after an hour at most; Telegram keeps a copy, and both ways say so (contracts 22) |
| **The bot and the app share functions and sessions** | the app runs root-owned copies of the bot's modules as programs, not the bot; sessions live in a scope of their own, so neither ends with the other (contracts 21) |
| **The editor and Claude write the same file** | open files are looked at every 3 s, the PC refuses a save over a version that he has not seen, Compare shows both (ui-code.md 5) |
| **A folder from somebody else runs a program because he looks at it** (git allows a repository to name some; tried) | every call of git switches them off (contracts 23.3) |
| **Test machines take the memory of others** (seen on 23 December: a trial machine beside builders) | one at a time, only with 6 GB free and no builder at work, stopped below 2 GB (test-machines.md 2) |
| **Load** | figures are read only while watched; screen streams stop when hidden, locked or unacknowledged; at most 4 per PC; no speed test while a screen runs, and the app starts none while the other PC tests the same line |
| **Money** | AWS traffic of screens and downloads through the server (section 1), without a cap; a screen left open stops when it is hidden or locked; no paid service added |
| **Data** | deletes, removals and user deletion need a held button (and PIN where `danger`) and list what goes; closing a terminal ends what runs in it, Lock everything does not; girni empties its trash every 10 minutes (said on the button) |

## 10. What cannot be undone: order, dry run, way back

| Step, in this order | Dry run | Way back |
|---|---|---|
| mercy: `gstreamer1.0-nice`, `gstreamer1.0-plugins-bad`, `gir1.2-gst-plugins-bad-1.0` (done on 23 December, 06:33: 34 packages with what they need, none upgraded or removed) | `apt-get -s` first, stop on any upgrade or removal | `vpc/uninstall.sh` removes exactly what was added (`packages.txt`) |
| the server: a throwaway app that tries the way through (he said yes on 23 December, 06:57; no commit and no push, `pc.docketrun.in` for some minutes; install.md 2, "Trial") | its image was tried on mercy | delete it, which happens in any case |
| one commit and push of the bot's repository (he allowed it once this is built, reviewed and tested) | diff read before | revert commit |
| new app on the Docketrun server with a TCP router (production; he approved this app) | tested locally with the same Traefik version | stop the app; nothing else depends on it |
| mercy's bot with the buttons of the virtual PC: the running folder is copied to `~/.cache/bot-before-vpc`, then the working copy goes over it | the bot's tests; both folders compared before (install.md 3) | copy it back and restart the bot |
| mercy: root service, `/opt/vpc`, units, GNOME extension, menu button of the chat | `install.sh --dry-run` | `vpc/uninstall.sh` |
| mercy's PIN hash moves to a root-only file; the user's copy is deleted | copy and read it first | set a PIN again with `sudo vpc pin` |
| every later version on a PC | `install.sh --dry-run`; the build number has to be new | by itself when the page does not start; by hand `install.sh --back` |
| he: mercy's DNS entries (A and CAA), best before he types the PIN in the app for the first time (decision 2) | after mercy's first real certificate | delete the records |
| after his word: girni, the same as mercy, its bot through `./deploy.sh` (2 packages; `plugins-bad` was there before and stays) | as for mercy | `vpc/uninstall.sh girni` |
| he: girni's DNS entries | after girni's first real certificate | delete the records |

## 11. Release

**The work goes on while he sleeps** ("don't stop when I sleep"). Waves, rounds and the release up to mercy need nothing from him; where he has not
decided, the defaults of section 13 hold. A usage limit only pauses the work: an hourly job in the lead's session looks for work that has stopped and
starts it again after the reset ("after 4:30") with the same run folder, so that nothing finished is built twice. Only this waits for him: girni
(decision 1), his word "delete" for the trial app (install.md 2), the DNS entries, connecting his phone and typing the PIN, one log-out at mercy
(GNOME loads the extension for the window list and the clipboard page only at login; until then these two pages say so), the repository for Coolify's
GitHub App if it cannot read it yet (install.md 2), and whatever a permission gate refuses. Never without him, whatever it costs in time: a change to
his live apps, paid services, deleting his data.

First **rounds until one changes nothing**, as he ordered ("again fix everything, review, test"):

1. Every command of tests.md 1 runs, and the checklist of security.md 8.
2. Fresh reviewers read the finished diff side by side, one part each: `security-sentinel` the root service with access and the shared code
   (`vpc/common/**`: levels, protected things, file operations, terminal bridge) and `vpc/root/push/**`, the front with the door, and the agent with the chat;
   `santa-reviewer` the screen, the app core, every area package and the installer. The saved workflow `review` does such a round.
3. Every finding is fixed, or it stands in the report with the reason why it stays. If code changed, the next round follows with new reviewers. The
   three security parts are read at least twice.

**His order of 08:21, "deploy … and test the whole app", sets what comes around these rounds:** before them every control is pressed and every picture judged (P22), and the machines run the whole table on every Ubuntu and every disaster (P18, P19); after
them the visual check once more for what looks different since, the run on the real mercy (tests.md 3), commit and push, the front on the server and mercy with its bot; right after the installation the same table on the installed mercy, for every row that
can be put back; then his DNS entries, his phone and the rows that need his hand; and after one word from him girni the same way. test-machines.md 7 has the order in full. Exact steps and what is approved already: install.md 3. Nothing goes live with an open serious
finding.

## 12. Not in this version

Windows PCs and setup files (`.exe`, `.deb`), which come next with a specification of their own; in the editor language servers, completion by a model, a debugger, commits and pushes by a button (he does these through Claude or in the terminal), and replacing in many files at once; Ubuntu versions without support, other distributions and desktops; a Bot API server of our own for
larger files in the chat (contracts 22.5); transfers that go on while the phone has put the app to sleep; TURN or a relay nearer than Stockholm; an APK file of our own; working without a connection; a number on the app's icon; letting somebody in or
changing anything from a notification; push for the Telegram door (its windows have none); speed test between the PCs; per-program UDP traffic or speed limits; monitor
brightness (decision 16); TPM unlock of mercy's disk; listening to a microphone and colleagues' notifications (both belong to other people too, and he
did not ask for them); live video from the camera (a picture per tap is built; Face Guard holds the camera all the time); seeing the lock or login
screen; images in the clipboard (a picture goes over as a file); anything on the Docketrun server beyond the one app; changes to RustDesk, AnyDesk,
Deskflow or the sudo askpass helper.

A few settings only through the live screen: adding a printer, choosing the alert sound, user and password of desktop sharing, installing
languages, language of the login screen, clearing an app's cache, a user's picture.

A third PC is prepared (one list of PCs, install.md 6), but none is set up or tried: his bot runs on two.

## 13. Open decisions (only he can make them; the plan builds on the default)

| # | Question | Default | Otherwise |
|---|---|---|---|
| 1 | **Answered on 23 December, 09:50: yes, after it has proven itself on mercy.** One word for girni: install the virtual PC there too, screen, keyboard and all, where colleagues work with the same login? The lead asks it now that he is awake, together with decisions 2, 9 and 16 | built for girni, but not installed: his order covers it ("wherever the Telegram bot is installed"), but girni is a live office PC, and changes there need his word. Until then he has the virtual PC of mercy only: girni's card says that it is not set up yet, and the chat works for girni as it does today | step 7 of install.md 3 runs right after mercy |
| 2 | CAA entries at BigRock: mercy's before he types the PIN in the app for the first time? About ten minutes, only he has the login | the release does not wait for them, and the app says for which PC one is missing. **Setting them first is strongly advised**: without them everybody at girni's shared login can take mercy, his own PC, with root (section 9) | two CAA records, each with the PC's own Let's Encrypt account, and two A records (install.md 2). Or the keys of the Docketrun server and the GitHub token leave girni's login |
| 3 | New PINs (the present one stands in a chat log) and one for girni | mercy keeps the chosen PIN; girni stays "look only" until he sets one from his phone | he changes them in the app or with `sudo vpc pin`; nothing to build |
| 4 | Keep the sudo askpass helper and `docker` group? Then the PIN does not stop programs already on the PC | keep them; say so | removing them also stops Claude sessions using sudo |
| 5 | mercy after a restart | disk password stays; Restart is offered with the warning | TPM unlock (a change to the PC), or hide Restart |
| 6 | Faster screen from far away | no TURN; direct WebRTC where possible, else through the server (about 0.4 s) | a free Cloudflare TURN key adds a setting |
| 7 | Update the server's Traefik (3.7.17 has a memory hole) | left as it is (production) | update to 3.7.23 |
| 8 | A second "launch bot" only for opening the app | not used (`bot_ids` takes it without code) | he creates it in BotFather; the menu buttons move to it |
| 9 | How often the PIN: every time for danger, and once a day in a computer's browser, or "once every few hours" for everything, as he was told (he did not answer)? The lead asks it before his phone is connected | stricter than he was told: a phone with fingerprint stays open 4 hours; every other device until 15 minutes without use, 4 hours at most, and a computer's browser asks for the PIN once a day besides its passkey; what is marked danger (restart, users, packages, girni's network and so on) asks every time | three switches make it "every few hours" everywhere: `idle_minutes: 240`, `danger_minutes: 240` (connecting a device and changing the PIN still ask), `pin_days_computer: 30` |
| 10 | A computer that is not his | "Only for today" offered | removed |
| 11 | girni package updates | allowed behind PIN with the list shown (`updates: allow`) | `list_only` |
| 12 | Hearing mercy's sound with its screen | built, off until tapped | left out |
| 13 | Forward mercy's notifications to the chat | a switch, off | on |
| 14 | The chat's Claude login, GitHub login and Face Guard unlock need no PIN; move them behind the app's PIN? | left as the chat works today (he asked for logins in the bot) | they become `D` actions in the app and leave the chat (one more package after this release). Opening a project stays in the chat without a PIN either way. Only after this change does a project opened from the chat always run on his Claude account, which a stolen Telegram session cannot get into |
| 15 | May the app change girni's address, `eth0` or firewall, and unlock its locked screen? | yes, behind the PIN. A change that he does not keep goes back after 60 s, as everywhere. But that does not protect others: the app reaches girni through the server, so he sees no fault and can tap Keep although colleagues and mercy's bot no longer reach girni. The sheet says so, and a new address also has to go into `PCS` in the bots' `.env` | those rows are read only and `power.unlock` is refused on girni |
| 16 | May `ddcutil` be installed, so that the app can set the brightness of the monitors? And does he have the login of girni's board controller, the sure way to switch girni on? | no to both: brightness is left out, and girni is switched on by a signal from mercy, which has never been tried while girni was off | each is a small addition after this release |
| 17 | May name, password and PIN alone give control from a browser that was never seen before? | no: such a browser looks at once, and gets control after the number was typed on his phone, once for each browser and PC | yes: one switch in the app (`vpc.login.control`), no code. Then one false page that he types into gives a stranger a terminal with root |
| 18 | **Answered on 23 December, 14:17: yes.** May a test account be made in Telegram's test environment, so that app and bot are seen in the real Telegram Web and Desktop? It is apart from the real Telegram, meant for developers, and would hold nothing of his | not until he says yes. Everything else of the visual check runs without it, and his own phone shows the rest | one more step of P22, not tried yet (visual-check.md 5) |

Answered by him or for him since: the chat's functions come into the app (his words of 07:54 and 08:04); while a phone gets a notification the chat gets the same message without a sound, and jobs, disks and "the
other PC does not answer" are told only on the phone; the name.

## 14. Not proven yet (the riskiest first; test before relying on them)

1. TCP passthrough through the real Coolify Traefik (proven on a local Traefik of the same version, not on the server), and whether Coolify may read
   the repository. The lead tries both beside the first waves (install.md 2, "Trial").
2. Real `init_data` from a client, a device key that survives in Telegram's web views, and one fingerprint value for both PCs (no real client was used).
3. Three Mutter capture sessions at once on mercy (if a second one is refused, the view "All monitors" shows one monitor at a time with a switcher),
   unlocking a locked GNOME session, and screen input on girni's real desktop (only on a virtual X server so far): the runs of tests.md 3 try them
   before he does. The shortcut that takes the pointer back from Deskflow (ui-screen.md 5) needs his laptop: tests.md 4.
4. NetworkManager's way back on a real network. First, with him at the PC, change the DNS server, do not tap Keep, and see that it goes back.
5. Touch and phone keyboard feel on his phone; a direct WebRTC path from outside. Installing and notifications on his phone: encryption, a real message
   through Google's service, two registrations and the offline page were tried in Chrome on mercy; Apple's, Mozilla's and Microsoft's services only answered a
   request without a subscription, and no phone has shown a message yet (tests.md 4).
6. The signal that switches girni on (it arrives at girni, but nobody has sent it while girni was off).
7. Every action that changes a PC for good or cannot be put back by a test: until he tries it, it has run only against fakes or as a recorded
   command. The run of tests.md 3 prints the list.
8. The editor under a finger and a phone's keyboard, on Android and on an iPhone: seen only in Chrome on mercy with a simulated touch screen. Claude Code itself in the app's terminal: its keys and pastes were tried through tmux with a program that
   prints what it gets, not with a real session.

## Detailed Implementation Plan

### Rules for every package

- Work in `/home/mercy/.cache/bot-next`. Change only the files of your package; if something else has to change, report it (P12, which works alone at
  the end, may do more: see there). No commit, no push.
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
- **What depends on the system of a PC** (contracts 24) is asked from the core, never written into an area: `useSystem` for words, keys and paths, `actions.has(id)` before a button is drawn. One test with `system: 'windows'` proves it.
- Look up current library docs (context7) before using a library API you did not check.
- **Every web package holds the phone layout of ui-shell.md 2.1**: `vpc/web/scripts/fit.mjs <your areas>` (from P6) ends without a finding, and each area brings its `scenes.mjs`. Its look comes from
  the design files (ui-shell.md 1) through the CSS variables and the kit of the core, never from colours or sizes of its own.
- Web packages load the skills `frontend-standards-always-follow` and `frontend-structure-standards` for the code, `frontend-design:frontend-design`
  and `app-screens` for the look, and check their screens with `ui-floor-check`. The direction, colours, type and sizes are fixed in ui-shell.md; the
  design skills are for hierarchy, spacing, wording and states within it.

### Order

Wave 0: P0. Wave 1, side by side: P1, P2, P4, P6. Wave 2, side by side as far as the
memory allows: P3, P5, P7, P8, P9, P10, P11, P13, P16, and P14, P15 and P20 when P8 (for P15 also P13) is done. Then P21, when P2, P4, P6 and P13 have handed in whole. Wave 3: P17, the design pass. Wave 4: P12, alone. Wave 5: P22, whose packs of pictures the lead gives to several agents (visual-check.md 4). Wave 6: P18, then P19 with
the machines, for which nothing else may be building. After wave 1 the lead runs the
walking skeleton `vpc/tests/e2e/test_skeleton.py` (front, door, root in test mode, agent, a WebSocket client): pair with a code, unlock with a PIN,
one `req`. It must pass before wave 2 starts. Beside wave 1 the lead makes the trial on the real server and looks whether Coolify may read the
repository (install.md 2, "Trial"); the building does not wait for either. Before wave 2 and before P12 the lead carries repairs of the running bot
over into the working copy (install.md 3), because P8 and P12 change files of the bot. The three GStreamer packages that P5 needs for the direct path
are on mercy since 23 December (install.md 1, step 2); nothing else is installed before the release.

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
| 8 | Terminal and files | Opus | 0, 4, 6 | high |
| 9 | Overview and system | Sonnet | 0, 4, 6 | medium |
| 10 | Network and devices | Sonnet | 0, 4, 6 | medium |
| 11 | Settings and desktop | Sonnet | 0, 4, 6 | medium |
| 13 | The app of its own: installing, new versions, notifications | Opus | 0, 2, 4, 6 | high |
| 14 | Claude in the app: projects, sessions, logins | Opus | 0, 4, 6, 8 | high |
| 15 | Files in both directions, in the app | Opus | 0, 4, 6, 8, 13 | medium |
| 16 | Files in the chat | Opus | 0, 2, 4 | high |
| 20 | The editor, with the terminal of the project beside it | Opus | 0, 4, 6, 8 | high |
| 21 | Web login with name and password | Opus | 0, 2, 4, 6, 13 | high |
| 17 | Design pass over every page | Opus | 7-11, 13-15, 20, 21 | medium |
| 12 | Chat, installation, end-to-end | Opus | 1-11, 13-17, 20, 21 | high |
| 22 | Visual check: every control pressed, every picture judged | Opus | 12 | medium |
| 18 | Test machines, the table and its cases | Opus | 12, 22 | high |
| 19 | The runs on every Ubuntu, and the repairs | Opus | 18 | high |

### P0. Shared code (Sonnet)

- **Goal**: the code every Python part imports, exactly as in contracts 1, 10 and 18; the list of PCs (contracts 2); the file rules of
  ui-terminal-files.md 2 ("Shared code") and contracts 15, once for user and root.
- **Files**: `vpc/__init__.py`, `vpc/pcs.json`, `vpc/pytest.ini` (`[pytest]`, `pythonpath = ..`),
  `vpc/common/{__init__,protocol,registry,protect,protect_rules,ptybridge,mask}.py`, `vpc/common/files/**`, `vpc/common/term.tmux.conf`,
  `vpc/common/actions/{__init__,core,system,network,devices,desktop,files,terminal,screen,push,claude,transfer}.py`, `vpc/requirements.txt` (all runtime libraries of the
  agent, also those that only later packages use: `aiohttp==3.14.5`, `dbus-fast==5.0.26`, `pulsectl==24.12.0`, `httpx==0.28.1`),
  `vpc/tests/conftest.py`, `vpc/tests/test_common_*.py`.
- **Others rely on**: `protocol.lp`, `b64u`, `unb64u`, `VpcError(code, msg, extra)`, the codes of contracts 5.5; `registry.load() ->
  dict[id, entry]`, `registry.for_pc(pc, shared) -> list[entry]` (with the levels and texts of that PC, as `ready` carries them),
  `registry.validate(id, args)`, `registry.level_for(id, shared) -> "L"|"U"|"R"|"D"`, `registry.TOPICS`, `registry.PAGES`;
  `protect.check(kind, name, op, pc, also=()) -> None | (level, why)` with `level` `danger` or `refuse`, `protect.stop_map(text)` and
  `protect.check_pid(pid, pc)`; the functions of `vpc.common.files` (contracts 18); `ptybridge.Viewer` (contracts 18; start from
  `study/a3-trials/bridge.py`).
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_common_*.py -q`. Registry: every id of contracts 10.3 exists exactly once with its level,
  `by`, guard, `ask`, `ask_if` and a `panel` of `PAGES`; `log: false` stands on exactly the ids of contracts 16; what can ask has a `before`, and
  `net.wifi.radio` reads "Turn Wi-Fi on …" and "Turn Wi-Fi off …" from one text; unknown keys and wrong types are refused; `level_for` of
  `net.dns.set` and of `sys.auto_updates` is `R`, on a shared PC `D`; `power.lock` asks on a shared PC only. Protected things: every row of the table
  in contracts 10.2 (NetworkManager: restart is `danger`, stop is `refuse`, on both PCs; CVAT is `danger` and `ssh.service` is `refuse` on girni only;
  `user@1000` and removing `network-manager` are `refuse`); from recorded `systemctl show` output `postgresql` on girni is `danger` through
  `postgresql@16-main`, and `user-runtime-dir@1000` `refuse`; `check_pid` on a fake `/proc` with the real titles and the cut kernel names of contracts
  10.2 protects the licence app, the data uploader, the shell and the terminal server above them and a process in a container of `cvat`, lets another
  program in such a terminal window go, and answers `danger` on a shared PC when Docker is silent; a program that the session bus started may be
  ended, the bus itself not. The bridge answers each tmux query once and strips it, stops reading at 128 KiB unacknowledged. The file tests of
  ui-terminal-files.md 3 (shared code).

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
- **Others rely on**: the socket ops of contracts 8; `rctx` of contracts 18; test mode (contracts 2); `vpc` commands (security.md 7); for P13 `setup(core)` of
  an area, the list `core.on_lock` and `core.push` (contracts 18), to which every message of contracts 16 is offered with its kind, page and tag (19.5) before it goes to the chat.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_root_core_*.py -q` and `/usr/bin/python3 -I -B -c "import sys; sys.path.insert(0,'.');
  import vpc.root.main"`. Tests: the real `init_data` of contracts 7 passes and an HMAC forgery fails; pairing MAC; web pairing number equals the Node
  side, and its limits; after three wrong numbers `web_begin` is refused and a connected browser still gets in; after `vpc.web.door {open: false}`
  that browser is out too, and its `auth` answers `door_closed`; a browser paired with `os` `android` is a phone (unlocked for 4 hours with its
  passkey), one with `windows` is not; seal and signed action from WebCrypto verify, replay and alteration fail; the Node side opens the `reply` of an
  enrolled and of a used fingerprint, and the text inside unlocks; an `R` action with a `secret` in its seal needs no PIN there; 20 parallel wrong
  PINs check at most 5; daily PIN of a browser; passkey without user verification refused, and `rp_id` is the host of the page's origin; a browser
  approved after 3 minutes (test clock) gets in with the nonce of its `hello`; `bio_enroll` refused to a device of girni's page, an old token answers
  `wrong_token` and does not count; with `danger_minutes: 240` a second `D` action passes without a proof and `vpc.pair.code` does not, with 0 neither
  does; `admin` with `pair`, `pin` and `on` only from uid 0, `status`, `devices` and `vpc.audit` answer exactly the fields of contracts 8 and 16; 1000
  requests of browsers make one question in the chat, and its button **Check** opens the app on the page where that browser asked; no message for a
  start or a finished action; broken, cut and random input in every field of `auth`, `pair`, `web_begin`, `web_reveal` and `web_resume` brings
  refusals only, and the service goes on; with a fake `core.push` a message of `access` is offered once, also with two owners, waits at most 5 s and goes to the
  chat without a sound when a phone took it, a forwarded one then not at all, `lock_all` and `off` call `lapse()`, and without `core.push` all is as before;
  the audit chain verifies, no `text` argument stands in it, and a `D` action that the agent runs
  (`power.unlock`) leaves its `act`; a new `events` connection first gets the pending change and the running jobs; unlock lifetimes; `lock_all` kills
  tokens.

### P3. Root actions (Opus)

- **Goal**: every `by: R` action of contracts 10.3 with the answers written there, the root guards of contracts 11, the `READS` `smart`, `bmc` and
  `terms` from the sources that contracts 8 names, root terminals (ui-terminal-files.md 1) and root files on the shared file code.
- **Files**: `vpc/root/areas/{system,network,files,terminal,devices,desktop}.py`, `vpc/root/verbs/**`, `vpc/tests/test_root_verbs_*.py`. One
  package because every line runs as root and is reviewed as one.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_root_verbs_*.py -q` with `exec: "record"`: the exact argv of each verb (with `--` before
  names, the package commands as contracts 10.3 writes them); a restart planned for 15 minutes later stands in the `change` of a session that starts
  afterwards, also when vpc-root itself was started again in between, and is gone after `power.cancel`; `net.ports`, `net.firewall.status`, the reads
  and `rfiles.*` answer in the shape of the contract; SSIDs never in argv; secrets never in argv or audit; a protected unit through `svc.system`
  answers `need_danger`, `sys.auto_updates` needs a seal on girni and is refused for on with `updates: list_only`; `smart` reads the numbers out of a
  recorded health page and `bmc` out of recorded `ipmitool` output with sensors that are off; stopping NetworkManager or `user@1000` is refused
  through every action, and so is an apt change whose simulation removes `network-manager`; girni refuses SSH and time changes; a network verb writes
  the pending file, arms the timer and undoes on rollback and at start; `firewall.enable` without an SSH rule refused, and `would_close` names a port
  that listens for others without a rule, not one of Docker's; root file paths with `..` refused; `rfiles.search` answers `{job}` and its rows arrive
  there; an upload that is cut ends with `offset`, one onto a full disk with its error; root terminal closes its scope.

### P4. Agent core (Opus)

- **Goal**: the user service that speaks the browser channel and runs areas (contracts 4, 5, 8, 9, 11 (`rev-a`), 12, 15, 18, the topics `devices` and
  `jobs` of 10.4, the audit lines of the agent core of 16); it locks again what the app unlocked (contracts 7); it starts the door again when that ends;
  test mode with `fixtures` (contracts 2).
- **Files**: `vpc/agent/{__init__,main,server,session,dispatch,rootclient,ctl,config,context,env,jobs,changes,relock,transfer,door}.py`,
  `vpc/agent/areas/{__init__,core}.py`, `vpc/tests/test_agent_core_*.py`, `vpc/tests/e2e/{stack.py,test_skeleton.py}`. aiohttp on the Unix
  socket; area modules loaded by `pkgutil`; the door started as a child with its stdin held.
- **Others rely on**: `ctx` with `root.notice` and `root.forward(…, chat)`, `local_ctx`, `Topic`, `Stream`, `SOCKETS`, `ticket`, `transfer`, what `setup(app)` may
  use (contracts 18); `ctl.sock` commands (contracts 9).
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_agent_core_*.py -q` and the girni-Python run of tests.md 1. Tests with a fake root and a
  WebSocket client: handshake (`Origin` handed on, `caps` merged from two fake areas), refusals and close codes; 8 KiB before auth; a browser waiting
  for its number is not cut after 10 s, and a client that answers no ping is closed after 30 s; `R`/`D` through `req` answers `need_signed`; a `U`
  action asks `check` and answers `locked`, and so does a `U` topic; subscribe, pause, unsubscribe; `status` with nobody subscribed calls `read` once;
  `settings.set`, `svc.user`, `files.delete` and a finished upload leave a `use` line, `files.list` and `sound.volume` none; a killed door is started
  again, and `status` says `links: 0` until it has links; a ticket works once; upload resumes; download token once; a root ticket on `/ws/term`
  carries frames both ways through `term_attach`, and a root download and a resumed root upload arrive whole through `stream`, an error of its end
  too; agent `rev-a` restores after 60 s (test clock) and at start; Keep for it is accepted over the socket that was already open before the change,
  and then its `keep` runs; `ready.pc.caa` is the value of this PC's `config.json`; ctl `page` answers at once, with `up: false` after `off` and while
  the door has no link. **Locking again** (contracts 7), with a fake screen area: after `power.unlock` with `changed: true` the fake `power.lock` runs
  60 s after the last stream was closed or paused, not when a stream runs again in time, at once at the end of the app unlock, on `lock_all` and on
  `off`, at the next start, and never when nothing was changed; while a stream runs, the handler of `guard.unlock` is called again a minute before its
  `until`. After `off` no browser socket and no door is left, and a terminal of the app and a job still run.

### P5. Screen on the PC (Opus)

- **Goal**: ui-screen.md 5 and contracts 14 on both PCs, the topic `monitors`, and the audit lines `screen_open`, `screen_close` and `listen`. What
  the app sends has to work the same over the socket and over the direct path, which the agent does not see (contracts 14.4).
- **Files**: `vpc/screen/{__init__,main,mutter,x11,xlib,encode,rtc,input,keymap,clipboard,presence,frames}.py`, `vpc/agent/areas/screen.py`,
  `vpc/tests/test_screen_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_screen_*.py -q -rs` (with `VPC_XVFB` as ui-screen.md 6 says) and `/usr/bin/python3 -I -B -c
  "import sys; sys.path.insert(0,'.'); import vpc.screen.main"`. On mercy no test may be skipped, else girni's half or the direct path stays untried.
  Assertions: ui-screen.md 6.

### P6. App core (Opus)

- **Goal**: the shell every area plugs into: channel client, the page for Telegram (`/tg/`) and the one for a browser (`/`), connecting a device by
  code and by number, girni's own page, unlocking with PIN pad, fingerprint and passkey, Home, Paired devices, Activity, This app, search,
  confirm/hold, change bar, the `ask` sheet, `QuickGrid`, `SettingRows`, states, design system (ui-shell.md 1 to 9, 11; contracts 5-7, 10.5, 11, 17). What
  makes it an app of its own (ui-shell.md 10) is P13's.
- **Files**: `vpc/web/{package.json,package-lock.json,vite.config.ts,vitest.config.ts,tsconfig.json,index.html,tg/index.html,check.sh}`,
  `vpc/web/public/**` (icons, fonts via npm, `vendor/telegram-web-app.js`; `sw.js`, `offline.html` and the manifests come from P13), `vpc/web/src/{main.tsx,
  styles/**,core/**}`. Pinned: react 19.3.1, react-dom 19.3.1, @types/react 19.3.4, @types/react-dom 19.3.0, vite 8.4.5,
  @vitejs/plugin-react 6.4.0, typescript 5.9.3, vitest 5.1.2, @testing-library/react 16.3.3, @testing-library/dom 10.4.2, jsdom 31.3.0,
  @playwright/test 1.66.1, uplot 1.6.32, qrcode-generator 2.0.4, @tabler/icons-react 3.61.0,
  @fontsource-variable/atkinson-hyperlegible-next and -mono 5.3.1, @fontsource/cascadia-mono 5.3.1, and the xterm packages of
  ui-terminal-files.md (so that no other package adds a dependency).
- **Others rely on**: exactly the exports of contracts 17 (also `QrCode`, a component that draws one from a string), `core/testing.tsx`, and
  `check.sh <area>…` (type check of the core plus those areas through a temporary tsconfig, then their vitest, `--maxWorkers=2`; without an area the core
  alone). `holdPage` (contracts 17) is there from the start, because P8 calls it. `scripts/fit.mjs <area>…` (ui-shell.md 2.1) goes on from `look.mjs`; without an area it looks at the core's own scenes.
  On the card of a PC "⋯" opens the page `claude`.
- **Check**: `cd vpc/web && npm ci && npx tsc --noEmit && npx vitest run --maxWorkers=2 && npm run build`. Tests with a fake PC: pairing MAC, web
  number, seal and signature are checked by a small Python script of the test (`vpc/.venv`, `vpc.common.protocol`), which also seals the `reply` that
  the app has to open; `useAct` runs confirm, PIN and change bar, and on `need_danger` offers the protected action; Keep goes over a new socket for a
  change with `net: true` and over the present one for every other; a `count` that arrives with a new session shows Cancel; girni's offline card has
  [Switch on] only while another PC names it in `caps.wake`; `net.wifi.radio` asks for off and not for on, on a shared PC for both, and its texts name
  the right one; `useAct` of a job resolves with its id and shows no "Done."; with `danger_minutes` above 0 the PIN sheet comes only on `need_pin`; a
  fake `BiometricManager` with one place: enrolling girni keeps mercy's token, unlocking with one changes only that one, a `D` action changes none,
  `wrong_token` shows the keypad, girni's page offers no fingerprint; Paired devices and Activity draw the answers of contracts 8 and 16, and girni's
  card says "Set up" until a phone with the `origin` of its page is there; `QuickGrid` orders the parts of two fake areas and Home shows those meant
  for that PC; `SettingRows` draws every kind, greys `absent`, runs a row's `act`; an `ask` opens its sheet on any page, answers with `bt.answer` and
  closes on `done`; with `pc.caa` true from mercy and false from girni the sentence about the certificate names girni only; the browser page sends
  `android` or `ios` from a phone and an iPad; search order, and a hit on an action or a row opens the page of its `panel`; the Telegram bottom-button
  handler registered once; a name `<img…>` renders as text. Done-when of ui-shell.md 11.

### P7. Screen view (Opus)

- **Goal**: ui-screen.md 1-4 and contracts 14 in the app, with the edge between picture and mouse area that he can drag.
- **Files**: `vpc/web/src/areas/screen/**`.
- **Check**: `vpc/web/check.sh screen`. Tests: every gesture row in both modes; coordinates with letterboxing and zoom; wheel units; key
  latching; the edge as ui-screen.md 2 lists it; `release` on blur, `release` and `pause` on hide, `resume` on return; ack after draw; decoder rebuilt on error with `keyframe`; WebRTC falls
  back after 4 s.

### P8. Terminal and files (Opus)

- **Goal**: ui-terminal-files.md (user side on the shared file code; the same pages "As root" through P3's `rfiles.*` and `term.root.*`), and a session of Claude as a terminal (contracts 21, "As a terminal"). The terminal is where he works: tabs, two side by side, find, from prompt to prompt, his key row and commands, Claude Code as it should look. Of the text
  files this package only shows; editing is P20's, which takes `areas/terminal/pane.tsx` for its own page. Sending and
  downloading go through `upload.ts` and `download.ts` of the Files tab alone, because P15 puts its queue there.
- **Files**: `vpc/agent/areas/{terminal,files}.py`, `vpc/agent/term/**`, `vpc/agent/files/**` (trash, previews), `sessions.py` (only: move the
  environment part of `in_login_shell` into `login_env() -> dict`, same result; `SOCKET` from `CLAUDE_RC_SOCKET`, else as it is), `vpc/web/src/areas/{terminal,files}/**`,
  `vpc/tests/test_term_*.py`, `vpc/tests/test_files_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_term_*.py vpc/tests/test_files_*.py -q && .venv/bin/python -m pytest -q
  test_core.py && vpc/web/check.sh terminal files`. Assertions: ui-terminal-files.md 3.

### P9. Overview and system (Sonnet)

- **Goal**: ui-overview.md (agent side and app), with the quick switches Power mode, Screens off and Lock; also `pm2.op` and `power.wake`.
- **Files**: `vpc/agent/areas/system.py`, `vpc/agent/system/**`, `vpc/web/src/areas/{overview,system}/**`, `vpc/tests/test_system_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_system_*.py -q && vpc/web/check.sh overview system`. Assertions: ui-overview.md 4.

### P10. Network and devices (Sonnet)

- **Goal**: ui-settings.md 1-2 (agent side and app), with the traffic per program and container, its record, mercy's camera and the quick switches
  Wi-Fi, Bluetooth and Sound; guarded changes go to P3.
- **Files**: `vpc/agent/areas/{network,devices}.py`, `vpc/agent/network/**`, `vpc/agent/devices/**`, `vpc/web/src/areas/{network,devices}/**`,
  `vpc/tests/test_net_*.py`, `vpc/tests/test_dev_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_net_*.py vpc/tests/test_dev_*.py -q && vpc/web/check.sh network devices`.
  Assertions: ui-settings.md 4.

### P11. Settings and desktop (Sonnet)

- **Goal**: ui-settings.md 3 (rows of contracts 10.5, displays that also hold after the next login, apps with their permissions, windows, clipboard,
  notifications, Face Guard, `sys.sharing`), the quick switches Night light and Do not disturb, the GNOME extension (two builds: GNOME 42, and 46 to 51; test-machines.md 1).
- **Files**: `vpc/agent/areas/{settings,desktop,settings_rows}.py`, `vpc/agent/desktop/**`, `vpc/agent/helpers/**`, `vpc/extension/**`,
  `vpc/web/src/areas/desktop/**`, `vpc/tests/test_settings_*.py`, `vpc/tests/test_desktop_*.py`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_settings_*.py vpc/tests/test_desktop_*.py -q && vpc/web/check.sh desktop`.
  Assertions: ui-settings.md 4; the extension tried in a headless GNOME Shell (list, activate, close, clipboard).

### P13. The app of its own: installing, new versions, notifications (Opus)

- **Goal**: his order of 07:54. The same address as an installed app with shortcuts and an offline page; the look for new versions with its dialog; notifications
  from both PCs through a service worker, sent by vpc-root itself (ui-shell.md 10; contracts 19, 20). It goes through all layers, because each of them alone shows
  nothing.
- **Files**: `vpc/root/push/**` (encryption, addresses, sending, subscriptions; one file each), `vpc/root/areas/push.py`, `vpc/agent/areas/push.py`,
  `vpc/agent/push/**` (one watcher each), `vpc/changes.json`, `vpc/web/src/core/pwa/**`, `vpc/web/public/{sw.js,offline.html}`,
  `vpc/web/public/icons/{shots/**,screen-192.png,terminal-192.png}` and one `<name>-192.png` for each PC,
  `vpc/web/scripts/{manifests,pwa-check,shots}.mjs`, `vpc/tests/test_push_*.py`, `vpc/tests/data/push/**` (with `service.py`, the fake push
  service that P12 uses too).
  **Taken over from P6 when it has reported**: its first `sw.js`, `offline.html` and `manifest.webmanifest` (which the made ones replace), and for the few
  lines that plug the rest in `vpc/web/index.html`, `vpc/web/tg/index.html` (the plain text of ui-shell.md
  10.7), `vpc/web/package.json` (only the line `build`), `vpc/web/src/core/{start.tsx,types/pc.ts,state/nav.ts,net/handshake.ts,net/link.ts,shell/install.ts,
  shell/newBuild.ts,shell/Banners.tsx,pages/ThisApp.tsx,pages/CardStates.tsx}` with their tests. Areas are being built on the core at the same time: every
  single change leaves it compiling, and nothing that `core/index.ts` exports changes.
- **Riskiest first**: `scripts/pwa-check.mjs` with both registrations and the offline page, then a message from `vpc/root/push` to the fake service and back
  into that page. The words of the dialog and the rows come after that.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_push_*.py -q -rs`, the same on girni's Python (tests.md 1), `/usr/bin/python3 -I -B -c "import sys;
  sys.path.insert(0,'.'); import vpc.root.areas.push"`, `vpc/web/check.sh`, `(cd vpc/web && node scripts/pwa-check.mjs)`. Tests:
  - *encryption*: the bytes of RFC 8291 appendix A; what a test key opens is the text, filled up to 512; the JWT verifies, has the origin of the endpoint as `aud`, is
    used again within 11 hours and made anew after a 403;
  - *addresses*: every line of the checklist in security.md 8, in `push.set` and before sending; a redirect is an error;
  - *subscriptions*: refused for the Telegram door and for "only for today"; gone with the device on each way of contracts 19.2; `lapse()` leaves the kinds; 404 and
    410 clear it; a second PC's key is another one;
  - *sending*: `tell` is True for a phone, False for a computer, for a phone last used 15 days ago, for 500 and after 5 s; the later tries and `Retry-After` with the test
    clock; the newest of a tag wins; quiet hours over midnight; the limit of an hour does not touch `access`; the journal holds no address and no text;
  - *watchers* (test clock, faked topics): a job of 59 s says nothing, one of 60 s once, a cancelled one nothing, also over a restart of the agent; `vim` ended in front of him
    says nothing, `npm` with no viewer does; the disk speaks once and again only after it was free; `away` only after 5 minutes, only when the own name answers, and once;
    nothing is read while nobody wants it;
  - *page*: the kinds and quiet hours are sent as chosen; after an unlock a lapsed subscription is handed in again without a tap, and a browser that refuses gets the row; the
    dialog shows exactly the newer entries, never while something is held, and comes when the last hold ends; `v` higher and lower; every row of the table in ui-shell.md 10.1 by
    user agent and events; `{t: 'open'}` with an unknown page leads Home; `?view=lock` asks and does not lock;
  - *manifests*: one for each PC of `pcs.json`, ids and shortcuts as in contracts 20.1, every named picture is there in the named size.

### P14. Claude in the app (Opus)

- **Goal**: ui-claude.md and contracts 21: what the chat does with Claude and GitHub, on a page for each PC, by the bot's own functions run as a program. Face Guard is not here: P11 owns it whole.
- **Files**: `vpc/agent/areas/claude.py`, `vpc/agent/claude/**`, `vpc/web/src/areas/claude/**`, `vpc/tests/test_claude_*.py`, `vpc/tests/data/claude/**`. Nothing in the bot's files: what they lack is a request.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_claude_*.py -q -rs`, the same on girni's Python, `vpc/web/check.sh claude`, `(cd vpc/web && node scripts/fit.mjs claude)`. Assertions: ui-claude.md 5.

### P15. Files in both directions, in the app (Opus)

- **Goal**: ui-transfer.md 1 and contracts 22.1, 22.2: the queue, the page Transfers, the strip, sharing in and out, and the app's side of the chat's files (Send to chat, allowing a folder, the yes of `vpc.chat.files`).
- **Files**: `vpc/agent/areas/transfers.py`, `vpc/web/src/areas/files/transfers/**`, `vpc/tests/test_transfer_*.py`, `vpc/tests/data/transfer/**`. **Taken over**, for the lines that plug it in: P4's `vpc/agent/transfer.py`, P8's
  `vpc/agent/areas/files.py` and `vpc/web/src/areas/files/{index.tsx,upload.ts,download.ts,scenes.mjs}`.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_transfer_*.py vpc/tests/test_agent_core_transfer.py vpc/tests/test_files_*.py -q -rs`, `vpc/web/check.sh files`, `(cd vpc/web && node scripts/fit.mjs files)`.
  Assertions: ui-transfer.md 4.

### P16. Files in the chat (Opus)

- **Goal**: ui-transfer.md 2 and 3, contracts 22.3 to 22.5: files that he sends to the bot reach a folder of the PC he taps, and files of a PC reach the chat only with his yes in the app.
- **Files**: `chatfiles.py`, `files_ui.py`, `files_views.py`, `test_send_ui.py`, `test_chatfiles.py`, `vpc/common/files/names.py`, `vpc/root/areas/chat.py`, `vpc/agent/areas/chatfiles.py`, `vpc/tests/test_chatfiles_*.py`; for the few lines that plug
  it in `bot.py`, `agent.py`, `fakechat.py`, `panel.py` (which P12 goes on with) and P4's `vpc/agent/ctl.py` (an area may define `CTL: dict[str, async (ctx, args) -> data]`).
- **Check**: `.venv/bin/python -m pytest -q test_*.py`, `vpc/.venv/bin/python -m pytest vpc/tests/test_chatfiles_*.py vpc/tests/test_agent_core_chat.py -q -rs`, both also on girni's Python. Assertions: ui-transfer.md 4.

### P20. The editor, with the terminal beside it (Opus)

- **Goal**: ui-code.md whole, contracts 23: a real editor for phone and computer, opened from Files, from a project of the page Claude and from a path in the terminal; the project's tree, search and what git says; and the terminal of the same project beside it.
- **Files**: `vpc/agent/areas/code.py`, `vpc/agent/code/**`, `vpc/web/src/areas/code/**`, `vpc/tests/test_code_*.py`, `vpc/tests/data/code/**`. It takes `TerminalPane` from P8 and changes nothing there; the npm packages are P6's.
- **Riskiest first**: the editor under touch in the installed Chrome with the content policy of contracts 4 (`check.mjs`), then a save while something else writes the file, then git in a repository that names programs. After that the tree, the search, the tabs, the drafts, the two side by side.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_code_*.py -q -rs`, the same on girni's Python, `vpc/web/check.sh code`, `(cd vpc/web && node scripts/fit.mjs code && node src/areas/code/check.mjs)`. Assertions: ui-code.md 8.

### P21. Web login with name and password (Opus)

- **Goal**: contracts 25 and ui-shell.md 4.4 through all layers: vpc-root, agent, page. One package, because the rule about who may look runs through all three, and P2, P4 and P6 have handed in.
- **Files**, new: `vpc/root/auth/{login,passes}.py`, `vpc/root/areas/login.py`, `vpc/common/passwords.gz`, `vpc/web/src/core/login/**`, `vpc/tests/test_login_*.py`, `vpc/tests/data/login/**`. **Taken over** for the lines that plug it in: `vpc/root/auth/{pairing,devices,sessions,unlock,pin,web,keys}.py`,
  `vpc/root/{ops,notices,cli,config,store}.py`, `vpc/agent/{handshake,session,ctl}.py`, `vpc/web/src/core/{net,pages,state,shell,testing,types,act}/**`, with their tests.
- **Riskiest first**: the login itself with a recorded, altered and replayed message; then guessing from many addresses while he signs in from a known one; then the pass; then the page.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/test_login_*.py vpc/tests/test_root_core_*.py vpc/tests/test_agent_core_*.py -q -rs`, the first on girni's Python too, `vpc/web/check.sh`, `(cd vpc/web && node scripts/fit.mjs)`, and the walking skeleton. Assertions: security.md 8 (three lines), tests.md 25 and 26 as far as
  they go without the whole.

### P17. Design pass over every page (Opus)

- **Goal**: one app from one hand. An Opus designer goes over every finished page of P6 to P11, P13 to P15 and P20 with the design files (ui-shell.md 1): hierarchy, spacing, wording, states, motion, the same thing looking the same
  everywhere. He changes looks and texts, not behaviour, contracts or names that tests ask for.
- **Files**: `vpc/web/src/**`, `vpc/web/public/{offline.html,icons/**}`. He works alone in the web folder.
- **Check**: `(cd vpc/web && npx tsc --noEmit && npx vitest run --maxWorkers=2 && npm run build && node scripts/fit.mjs all)`; a picture of every page at 390×844 and 1440×900, light and dark, before and after, in `build-run/P17/`;
  in the report every page with what changed, or that nothing had to.

### P12. Chat, installation, end-to-end (Opus)

- **Goal**: ui-chat.md, install.md, the test over the whole registry (tests.md 1), the end-to-end run (tests.md 2) and the run on a real PC (tests.md
  3). At its end all packages work together: every command of tests.md 1 and every scenario of tests.md 2 is green. Nobody else builds in this wave,
  so a fault between packages that shows here is P12's to repair, in whatever file of `vpc/**` or `front/**` it lies: the smallest change, with a test
  beside the tests of that package, and each such file named in the report. A contract that is wrong goes to the lead first. For the new chat pages it
  follows `DESIGN.md` and loads `frontend-design:frontend-design`.
- **Files**: `bot.py`, `lead.py`, `views.py`, `home_ui.py`, `agent.py`, `fakechat.py`, `conftest.py`, `vpc_ui.py`, `vpc_views.py`,
  `test_vpc_ui.py`, `pytest.ini`, `.gitignore`, `CLAUDE.md`, `DESIGN.md`, `vpc/CLAUDE.md`, `vpc/install.sh`, `vpc/uninstall.sh`,
  `vpc/systemd/**`, `vpc/tests/test_whole.py`, `vpc/tests/e2e/**` (goes on from P4), `vpc/tests/real/**` (`test_reading.py`, `test_put_back.py`,
  `root_run.py`), `vpc/web/e2e/**`, `vpc/web/playwright.config.ts`.
- **Check**: every command of tests.md 1 in order, then `VPC_REAL=1 vpc/.venv/bin/python -m pytest vpc/tests/real/test_reading.py -q` (it only looks, also
  at mercy's three monitors), then `vpc/install.sh --dry-run`. All green; every scenario of tests.md 2 passes; screenshots saved; `ss -ltnp` unchanged
  after the run. In a scratch folder the installer refuses other files under a build number that is installed, and puts the version before back when the
  page does not start (install.md 1, steps 1, 3 and 9). The lead runs the whole of `vpc/tests/real` on mercy after the last review round, and on girni
  after its installation.

### P22. Visual check (Opus)

- **Goal**: [visual-check.md](visual-check.md): the list out of the code, a real press for each line, pictures before and after, sheets, packs, verdicts, and the repairs until nothing is open.
- **Files**: `vpc/web/qa/**`, `vpc/tests/chatlook/**` (the drawing of the chat, from the run folder's `chat-ui/`), and scenes that are missing. A fault is repaired where it lies, shared parts first, with the tests of that package green.
- **Riskiest first**: the JSX runtime over the whole app, with one area pressed to the end; then the bot; then the sheets with planted faults; then everything.
- **Check**: `(cd vpc/web && node qa/run.mjs --list)` (every place of the code is in the list; a control that is planted without a scene is reported), `(cd vpc/web && node qa/run.mjs --press)` (no dead control, no line in the console, no place without a press), nothing of `qa/` in the shipped build, the tests of the
  packages whose files it touched. When the packs are back: `(cd vpc/web && node qa/run.mjs --changed)` ends with 0.

### P18. Test machines, the table and its cases (Opus)

- **Goal**: test-machines.md 1 to 6: machines of every Ubuntu made without a hand on them, a world of stand-ins around them, a case for every function, and the table that the test writes itself.
- **Files**: `vpc/tests/machines/**`. A fault that a case finds in the first column is repaired as P12 may (the smallest change, a test beside the package's own, the file named in the report).
- **Riskiest first**: one machine of 26.04 with a real GNOME session and two monitors, the installer in it against the stand-ins, a paired client that gets a picture of the screen. Then the radio and Bluetooth. Then the cases.
- **Check**: `vpc/.venv/bin/python -m pytest vpc/tests/machines -q -k "not machine"` (the table refuses a row without a case, a cell without a result, a reason that is missing; the memory rule against made-up figures; no machine is
  started), `vpc/.venv/bin/python vpc/tests/machines/run.py 26.04-wayland` (exit code 0: every cell `works` or `not here` with a reason), and nothing of `qemu-system` left.

### P19. The runs on every Ubuntu, and the repairs (Opus)

- **Goal**: test-machines.md 5 and 7: all columns and all disasters, each fault repaired, until every column passes twice in a row without a change in between.
- **Files**: `vpc/tests/machines/out/**` (evidence, not committed), `vpc/tests/machines/cases/**`; repairs as in P18, in whatever file of `vpc/**`, `front/**` or the bot the fault lies.
- **Check**: `vpc/.venv/bin/python vpc/tests/machines/run.py all --twice` (exit code 0), every command of tests.md 1 again, `out/table.html` looked at row by row; the report holds the table's counts for each column, every
  `not here` with its reason, every repair, and how long a column took.
