# Decisions of the lead (23 December 2026, 02:35)

They settle where the reports disagree and what holds until the owner says otherwise. They win over `study/` and `research/`. His words in `00-USER-PROMPT.md` win over them.

## 1. How it hangs together

1. **Each PC serves the app itself, and TLS ends on the PC** (a11, r10; not on the server as in a9). `https://pc.docketrun.in` is mercy, `https://pc-girni.docketrun.in` is girni. The Docketrun
   server only passes encrypted bytes on: our own small Coolify app `vpc-front` (Go, in `front/` of the bot's repository) with Traefik labels for a TCP router that matches exactly these two names
   with TLS passthrough. Nothing else on that server changes: no change of its proxy, no other app. Never deploy a version whose TLS ends on the server, not even for a trial.
2. Each PC dials out to `vpc-front` and holds spare connections; no port is opened on a PC. The front knows a PC by a key of its own, never by the bot's key. It keeps no log of content or addresses
   beyond counters. When mercy is off, girni's address and the chat still work, and the other way round.
3. Certificates: each PC gets its own from Let's Encrypt (TLS-ALPN-01 through the passthrough). The CAA entry at his DNS provider is his step; until then the report says honestly that whoever
   controls the Docketrun server could get a certificate too.
4. **On the PC three parts**, all in one repository folder `vpc/`:
   - `vpc-agent`, a systemd **user** service (a5, a6): serves page and WebSocket, holds sessions, runs everything that needs no root. Own venv; helpers that need `gi` run under `/usr/bin/python3`.
   - `vpc-root`, a small root service with fixed verbs over a Unix socket (a10's `rootd`): keeps PIN, paired devices, audit log, sends notices, runs root actions after it has checked PIN and device
     itself. Installed root-owned in `/opt/vpc`. The agent never calls sudo.
   - `vpc-screen`, one child process per watched monitor (a1 on mercy, a2 on girni).
5. **One channel for everything**: messages with request, answer, event and stream over one WebSocket, plus own sockets for terminals and video, so that video never blocks a key. For the screen a
   WebRTC DataChannel is tried first, because the server is in Stockholm and a click over it shows after about 0.4 s; the WebSocket is the way back. STUN and IPv6 only, no TURN service until he
   decides. The pointer is drawn on the client, so moving it feels instant in every case.

## 2. Who may do what

- Two doors to the same app: Telegram (initData checked on the PC with Telegram's Ed25519 signature, not with the bot's key alone) and the normal browser (a11: number typed in the Mini App on a
  paired phone, then a passkey). A new device is paired once with a code from the PC: shown on its screen, or by `vpc pair` in a terminal, which also reaches him through a Claude session.
- Levels: look, use, root, danger, as in a10. **Terminal, mouse and keyboard, files, services and settings need an unlocked session** (PIN or fingerprint); figures may be seen without it.
- PIN: one per PC, kept only as a scrypt hash in a root-only file of `vpc-root`. mercy's is chosen; its hash waits in `~/.config/claude-rc-bot/pin.json` and moves into the root-only file at the
  installation. girni has none yet: there everything above "look" stays closed until he sets it from a paired device. PIN again for danger, changed in the app, longer ones allowed.
- An unlocked session holds 4 hours on a phone with fingerprint, on a computer until 15 minutes without use. Five wrong tries lock for 15 minutes, with a notice in the chat.
- The PIN is never typed into the chat, and no button in the chat does something dangerous.
- `sudo` with the askpass helper stays, because he ordered root for Claude on both PCs. So the PIN protects against somebody who comes in from outside, not against programs that already run there.
  Say so in the documentation and in the report.

## 3. Dangerous things

- A change that can cut the connection goes back after 60 seconds unless he taps Keep, on the new connection (a4, r7): NetworkManager checkpoint plus a root timer. Displays the same way (a6).
- **Nothing is refused that he asked for, but the app tells the truth before it does it**: mercy does not come back by itself after a restart or power off (disk password at every boot, Wi-Fi only);
  girni stays off after a power off; Wi-Fi off on mercy only for a chosen time. Such an action names the PC and the consequence, wants a held button and the PIN.
- girni: colleagues and live programs. The screen opens for looking only, "Take control" is a tap of its own; a notice on girni's screen says that somebody watches; his input waits while a colleague
  uses mouse or keyboard, with "Take over". Address, `eth0`, firewall, updates, restart, and everything on the list of what colleagues depend on (a7) count as danger. SSH and the time zone of
  girni cannot be changed in the app at all, because nothing could undo it from afar.
- The desktop lock may be opened behind the PIN and locks again when he leaves. Face Guard on mercy: the app never injects input while it is locked, and unlocks it only behind the PIN.
- Not built, because he did not ask and it is somebody's privacy: listening to a microphone, colleagues' notifications. Forwarding mercy's own notifications: a switch, off.

## 4. The app

- One responsive web app: React 19, TypeScript, Vite, no component library, own small parts; installable as a PWA. The direction "Signal Box" of r9 (mercy an iris circle M, girni a saffron square
  G, on every screen). Fonts, icons, xterm.js and Telegram's script are served by the PC; strict Content-Security-Policy, no third party.
- Screens: Home (both PCs, quick switches), then per PC: Overview, Screen, Terminal, Files, Settings, and the search over everything. Wide windows show several panes.
- Screen: all monitors, one at a time or all together; phone: trackpad by default, direct touch as an option, key bar, pinch and pan, keyboard; computer: absolute mouse, wheel, keys, buttons for the
  shortcuts that Telegram or the browser keeps, "Open in browser" for full keyboard capture; clipboard both ways where the client allows it.
- Terminal: tmux behind it (a3), xterm.js in the version that r3 names, phone layer of r3, as the user and as root, in any folder, several, they survive a closed app.
- Settings: the registry of a6 is the list; every row that can be reached from outside is there, the others say why not and open the live screen.
- Every action is an entry in one registry on the PC (name, arguments, level, whether it can cut the connection, what it says before and after). Page, search, chat and tests use the same registry.
- The chat panel (built separately in `~/.cache/bot-next`) opens the app with an inline `web_app` button and the menu button.

## 5. What gets installed

- mercy and girni, with apt and without upgrading anything else: `gstreamer1.0-nice`, `gstreamer1.0-plugins-bad`, `gir1.2-gst-plugins-bad-1.0`. Python packages only in the venv of `vpc/`.
- mercy only: `vnstat`; our own small GNOME extension for windows and clipboard (works after his next logout; until then the window list says so).
- Not without him: `ddcutil`, `bpftrace`, anything about Traefik, RustDesk, AnyDesk, Deskflow, the BMC, TPM unlock, colleagues' logins.

## 6. For the report in the morning (only he can decide)

1. A PIN of its own for girni, and a new one for mercy, because the present one stands in the chat.
2. The CAA entry at his DNS provider.
3. mercy after a restart: keep the disk password (then it stays off until he types it) or let the TPM open it.
4. Faster screen from afar: a Cloudflare TURN account (free up to 1,000 GB a month), a relay in India, or as it is.
5. The Traefik version on the Docketrun server has a known hole (r10); may it be updated?
6. A second "launch bot" (r10), and later the logins of the chat behind the PIN.
7. girni's GitHub login may delete repositories; "Log in again" in the bot gives it one that may not.
8. Other remote programs that stand open on both PCs: Deskflow, RustDesk 1.4.0, AnyDesk, TeamViewer, playit.

## 7. Order of the work

Specification (several files under `spec/`, contracts first), tested by fresh readers; then building in packages with own files; then review by people who did not build it (security twice);
tests on both PCs with real clients (phone size and desktop size, headless Telegram frame, plain Chrome); repair; again. Commit and push once at the end ("Yess after the virtual pc"), then the
deploy. Nothing goes live with an open serious finding.
