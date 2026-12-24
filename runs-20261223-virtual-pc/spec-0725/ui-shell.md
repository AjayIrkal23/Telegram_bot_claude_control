# The app: shell, design, doors, home, search, states

Part of [SPEC.md](SPEC.md). Package "web core". Data and calls: [contracts.md](contracts.md) sections 4, 5, 11 and 17.

One React 19 + TypeScript app built by Vite, no component library, no third-party request at run time. Two entry pages from the same
source: `tg/index.html` (Telegram door; loads `vendor/telegram-web-app.js` first in `<head>`) and `index.html` (browser door, installable
PWA). Never route with `location.hash` (Telegram passes its launch data there); navigation is in memory plus the History API, so that the
browser and Android back gestures work. `?pc=<name>` and `?view=screen|terminal|approve|devices` only choose the first screen (`devices`: Paired
devices).

## 1. Design "Signal Box"

Each PC is one line that never looks like the other. The worst mistake is acting on the wrong PC, so every screen shows which one it is.

| | mercy | girni |
|---|---|---|
| Mark | circle with **M** | square with **G** |
| Fill / text on fill | `#5B4BD6` / white | `#F29A1F` / `#1F1400` |
| Line colour for text and the rail | light `#5141C4`, dark `#A99BFF` | light `#9A5300` (rail `#B36200`), dark `#FFB454` |

Mark, colours and place come from `pcs` in `config.json` (contracts 2) as CSS variables, never from the name of a PC.

- Neutrals come from the Telegram theme (`secondary_bg_color` page, `section_bg_color` cards, text, hint, separator, header). The browser door
  follows `prefers-color-scheme` with: light page `#EFEFF4`, card `#FFFFFF`, text `#101114`, hint `#5F6368`, separator `#D9D9DE`; dark page
  `#111317`, card `#1C1F24`, text `#F2F3F5`, hint `#9AA0A8`, separator `#2C3038`. Hint, link and danger colours are mixed toward the text
  colour until they reach 4.5:1 on the card (Telegram's defaults fail it).
- Danger: the theme's destructive colour (corrected as above), always with an icon, striped edge and words. No amber warnings (amber is girni).
  Online is a filled dot in the line colour, offline a hollow ring, connecting a half disc. No green or red dots.
- Type: Atkinson Hyperlegible Next (self-hosted variable font): PC name 22/700, row 16/400, note 13/400, tile value 24/700 with tabular
  figures. Atkinson Hyperlegible Mono for addresses, paths, ids. Cascadia Mono in the terminal. Icons: Tabler; the filled variant means "on".
- Shape: card radius 12, sheet 16, line rail 4 px on the left edge of everything that belongs to a PC, rows 48-56 px, touch targets at least
  44×44.
- Meters: 20 ticks in the line colour, ticks above 90 % in the danger colour, the number always written; network as a 60 s sparkline. No
  donut charts.
- Motion: press 80 ms, switch 160 ms, push and sheet 240 ms, exit 180 ms; `document.startViewTransition` where present; numbers never
  animate; `prefers-reduced-motion`: opacity only; Android user agent with performance class `LOW`: no blur, no transitions.
- Haptics (phones): selection (PC or segment change), light (switch, key), medium (long press), heavy (hold completed), success / warning /
  error (result). A setting turns them off.

## 2. Layout

By the width of the app box (container queries), never by platform: Telegram Desktop and Web open narrow and can grow.

- below 600 px: content, bottom tab bar `Overview · Screen · Terminal · Files · Settings`, a round search button beside it; sheets rise from
  the bottom; nothing important in a top corner.
- 600–959 px: a 72 px icon rail on the left, content.
- from 960 px: 248 px sidebar (search on top, both PC lines with their sections), 320 px list, the rest detail. Overview tiles 4-6 per row,
  "Both" puts the two PCs side by side.
- Safe areas: `--tg-safe-area-inset-*` plus `--tg-content-safe-area-inset-*`, else `env(safe-area-inset-*)`; height
  `var(--tg-viewport-stable-height, 100dvh)`.

Header of a PC screen: mark, name, place ("home desktop" / "office server, shared"), lock state ("unlocked 27 min"), the other PC's mark on the
right (one tap switches, same tab). Telegram header tinted: `setHeaderColor(mix(theme header, line fill, 14 % light, 24 % dark))`.
Screen and terminal keep a 3 px frame in the line colour and a name chip, also in full screen. `document.title` names the PC.

## 3. Telegram integration (only when `initData` is present)

`ready()`, `expand()`; `disableVerticalSwipes()` while the screen, a terminal or a slider is on view; `enableClosingConfirmation()` while a
terminal or screen is open or a change is pending; `BackButton` shown on every screen except Home (Desktop closes the app on Escape
otherwise); register `MainButton`, `SecondaryButton`, `BackButton` handlers once; `themeChanged`, `viewportChanged`, `safeAreaChanged`,
`activated`/`deactivated` (pause topics and streams); full screen only from a tap (`requestFullscreen` when available, else hide the button);
`openLink` for links. On Desktop and Web a button **Open in browser** (`openLink("https://<host>/?pc=…&view=screen")`) for full keyboard
capture, with the line "The browser is connected separately once."

## 4. Doors

### 4.1 Connecting a device (no key yet)

```
(M) mercy                              
Connect this phone to mercy
On the PC run  sudo vpc pair           (or: in a Claude session, ask for the pairing code)
[ Paste code            ]  [ Scan QR ]      Scan QR: phones only (showScanQrPopup)
[ Connect ]
Browser only, below:  [ No code at hand? Connect by number ]
```
States: wrong code (`wrong code, 2 tries left` from the PC), expired, the PC offline, Telegram data too old ("Close and open the app again").
Each PC is connected on its own; Home offers "Connect girni" on girni's card when only mercy is connected.

**girni's own page.** While mercy is off, `pc.docketrun.in` does not load and only girni's page (`pc-girni.docketrun.in`) is left. For the browser it
is another origin with a key of its own, so the phone has to be connected there once while mercy is on. Until girni's topic `devices` holds a
phone with that `origin`, girni's card and its page "Paired devices" say "Not ready for when mercy is off · Set up": [Show code]
(`vpc.pair.code`) with [Copy], and "In the chat: girni › Status › Paired devices › Open girni's page. Paste the code there." The name proposed there
is "Ajay's phone (girni's page)". (girni is installed together with the new chat panel, so that button is there by then.)

### 4.2 By number (browser door)

Nothing is sent before the tap on **Connect this browser** (link scanners open addresses). Then: two switches "My computer" / "Only for today",
the number in 44 px tabular digits `5456 7992`, "Open the bot on your phone, tap Check, type this number.", a countdown of 5 minutes,
[Cancel]. After approval: "Name this browser" (prefilled "Chrome on Windows"), then "Use fingerprint or face here next time?" (passkey; skip
allowed; not offered for "Only for today"). Refused: "Not allowed." / "Too many tries. Open the app on your phone and tap Paired devices →
Connect a browser."

On the phone (`?view=approve` or Paired devices → Connect a browser): a large number field (digits only), [Allow]; then the PIN sheet. A number that fits
no request: "No browser shows this number. If you typed it correctly, somebody is in between: close that page."

### 4.3 Unlock sheet

Mark and name of the PC, dots, own keypad (the system keyboard is not used, so the browser never saves the PIN), [abc] for letters, [Use
fingerprint] (Telegram phones with a token, `BiometricManager`; on failure or `wrong_token` the keypad stays) or [Use passkey] (browser). Wrong: shake, "3 tries
left"; locked out: "Try again at 14:05". Daily PIN of a computer: after the passkey, "One more step for today: your PIN". No PIN on the PC yet:
"girni has no PIN yet. Set one now." (entered twice, rules from contracts 7). The idle lock shows the sheet over the current screen; after
unlocking, the screen goes on.

After the first PIN unlock on a phone, and after one that followed `wrong_token`: offer "Unlock with fingerprint next time" (`bio_enroll`), on
mercy's page only. Telegram has room for one value per bot: it holds the tokens of both PCs, and writing one keeps the other (contracts 7).

## 5. Home (`/`, both PCs)

```
Your PCs                                             [activity] [lock]
┃(M) mercy                                 ● 182 ms      ┃
┃ home desktop · unlocked 27 min
┃ CPU ▮▮▯▯▯▯▯▯ 12 %    RAM 14 of 30 GB    ↓2.1 ↑0.3 MB/s
┃ [Wi-Fi ›]  [Bluetooth ›]  [Mute]  [Lock]
┃ [ Screen ]   [ Terminal ]   [ Files ]   [⋯]
┃[G] girni   office server, shared · used 3 min ago
┃ CPU … RAM … ↓ … ↑      [Mute] [Screens off] [Lock] [⋯]
┃ [ Screen ]   [ Terminal ]   [ Files ]   [⋯]
( Search both PCs )
```
Each card connects to its own PC: figures from topic `live`, quick switches from `QuickGrid` (`where: 'home'`: the parts whose `home` fits this
PC, by order), "⋯" = restart, power off, Claude sessions in the chat. Offline: grey card, hollow ring, "offline since 01:40", last figures with their
age, actions off; when another connected PC names it in `caps.wake` (today mercy names girni), the button [Switch on] runs `power.wake` there and the
card says "Signal sent, waiting for girni · 2:41"; else "cannot be started from here" (mercy). Not connected yet: one button "Connect girni". Both
cards fit on 390×844 without scrolling. The page served by girni (used when mercy is off) shows girni's card and the line "mercy: open
pc.docketrun.in", because mercy does not accept girni's page.

## 6. Search

Field at the bottom on phones, on top of the sidebar when wide; Ctrl/Cmd K or `/`. Covers: the PC's registry (title and words: reboot/restart,
ip/dns/gateway), settings rows (`settings.index`), and names from open topics (processes, services, containers, apps, networks, devices). A
result shows its path ("Settings › Network › Wi-Fi"), the PC mark, the current value and an inline switch when it is a toggle. Order: exact,
prefix, word, subsequence, then use count; empty field: recent. Chips: All, Settings, Actions, Apps, Files (files search in the Files tab).
A thing the PC lacks stays findable, greyed, with its reason. Pins and order are stored on the PC (`prefs`).

## 7. Paired devices, Activity, This app (from Home's [activity] and the sidebar)

- **Paired devices** (topic `devices`; the phones and browsers that may control this PC, not its hardware): list with door, phone or computer, last
  use, "this one"; rename, remove; **Lock everything** on top and usable before the unlock, because a message about a new device leads here; **Add a
  device** (`vpc.pair.code`, shows the code and a QR); **Connect a browser** (`vpc.web.door {open: true}`, then the approve screen); on girni "Set up" for
  its own page (4.1); switch "Browser door" (`vpc.web.door`; off: "No browser gets in, also none of yours, until you switch it on in the app inside
  Telegram"); "Remove all browsers".
- **Activity**: the audit log, newest first (`vpc.audit`, 100 at a time; what leaves a line and what it shows: contracts 16), running and finished jobs
  with progress and Cancel.
- **This app**: version and build of both PCs, PIN change, fingerprint on/off, haptics, keyboard shortcuts list, install button, **Lock
  everything** (`vpc.lock_all` on every PC that is connected), **Turn off virtual PC** (SPEC.md 7), and the honest sentences: "This page comes directly
  from the PC. The Docketrun server passes encrypted data: it can cut the connection, not read it." While `caa` in `config.json` is false it goes on:
  "But the DNS entry that stops this server from getting a certificate of its own is not set yet. Until then whoever controls it could show you a page of
  his own and take your PIN." Then: "Whoever controls the PC, the DNS of docketrun.in, or this device and its browser extensions can see what you do
  here." and "The PIN protects against somebody from outside, not against programs already running on the PC."

## 8. Confirming, changes, offline

- Whether an action asks, and with which words, stands in the registry (`ask`, `ask_if`, `before`; contracts 10.1); pages only fill in `vars`.
- `ask: tap`: Telegram `showPopup` (browser: own dialog), Cancel focused, names PC and effect.
- `ask: hold`: own sheet: PC mark and name, what happens (the `before` text, lists), striped edge, **hold 1.2 s** (keyboard: type the PC name),
  Cancel focused; then the PIN sheet for `D` (with `danger_minutes` above 0 only when the PC answers `need_pin`). Answers of Telegram popups are
  never trusted for a `D` action.
- A pending change: "Applying…" → with `net: true` "Reconnecting to mercy. Goes back in 47 s" (the app opens its sockets anew, because only a new one may
  keep; contracts 11) → Telegram bottom buttons **Keep on mercy · 31 s** (line fill) and **Go back now** (browser: a bar at the bottom with the same
  two) → "Kept" or "Went back, nothing changed". While pending, other risky controls of that PC are off and the closing question is on. `count`:
  "Restarting mercy in 8 s", for a later one "Restarts at 14:05", with **Cancel**, on every device and also after the app was opened again. `timed`:
  "mercy is offline on purpose, back in 4:12", a countdown on the card and the screens.
- A question of the PC (`ask`, today only Bluetooth pairing) opens as a sheet on whatever page is on view: the device's name, then the number to
  compare with Yes and No, a field for its PIN, or "type 123456 on the keyboard". It answers with `bt.answer` and closes on `done`.
- Protected things (contracts 10.2): what is refused is greyed with its reason; what needs `danger` opens the hold sheet with its `why`, also when
  the PC finds that out only at the tap (`need_danger`).

## 9. States every screen handles

| State | Shown |
|---|---|
| Loading | after 150 ms a skeleton shaped like the result, values "—"; after 10 s "mercy has not answered", [Retry] [Use the chat] |
| Offline | the screen keeps the last values greyed with age, actions off, "Reconnecting…" (retry 1 s doubling to 10 s, at once on `online` and when visible) |
| Server or link down | banner "Reconnecting…"; after 30 s "The chat still works" with a button back to the chat |
| Not allowed / not connected | full screen, one sentence, the one next step (4.1) |
| Refused | sheet "girni refused", the PC's reason, the safer way if one exists; never a bare code |
| Nobody logged in, locked screen, no hardware | the control is absent or greyed with one sentence; "Unlock girni" where that is the remedy |
| Empty | one sentence and one button ("No terminal open." [New terminal]) |
| Somebody at girni | banner "A person is using girni. Your input is held." [Take over] |

## 10. PWA

`manifest.webmanifest` (name "Virtual PC", `display: standalone`, `start_url: "/"`, icons 192, 512, maskable 512 and apple 180 drawn as SVG
(the two marks) and rendered by the build). `sw.js` caches only `offline.html` ("mercy does not answer", with a link to girni's page, and the other
way round) and icons; pages and scripts always come from the network. Install
button from `beforeinstallprompt`; on iPhone and iPad the sentence "Share → Add to Home Screen" (the installed app keeps its own key: install
first, then connect). When `config.json` `build` differs after a reconnect: banner "New version — Reload".

## 11. Done when

Screenshots of Home, the unlock sheet, a hold sheet, search and the change bar at 390×844, 1280×800 and 1440×900, light and dark, both
PCs, show nothing cut off, overlapping or wrapped button labels, contrast ≥ 4.5:1, targets ≥ 44 px (skill `ui-floor-check`); keyboard alone
reaches every control with a visible 2 px focus ring in the line colour; `prefers-reduced-motion` removes movement.
