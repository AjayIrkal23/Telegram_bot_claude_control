# The app: shell, design, doors, home, search, states

Part of [SPEC.md](SPEC.md). Package "web core", section 10 package "installed app". Data and calls: [contracts.md](contracts.md) sections 4, 5, 11, 17, 19 and 20.

The app is called **Docketrun Assist** (contracts 1). One React 19 + TypeScript app built by Vite, no component library, no third-party request at run time. Two entry pages from the same source:
`tg/index.html` (Telegram door; loads `vendor/telegram-web-app.js` first in `<head>`) and `index.html` (browser door, installable PWA). Never route
with `location.hash` (Telegram passes its launch data there); navigation is in memory plus the History API, so that the browser and Android back
gestures work. `?pc=<name>` and `?view=<page id>|approve|lock` only choose the first screen (contracts 17).

## 1. Design "Signal Box"

**The design files win over this section.** Logo and icons are chosen ("The switch", `/home/mercy/.claude/runs/20261223-virtual-pc/design/logo/final/`). The first theme he rejected ("very non-professional"), so nothing else is taken from `design/`: the final visual rules
(colours, type, sizes, spacing, motion, the look of every part, also of the editor and the terminal) come from `design2/` beside it (`DESIGN-APP.md` "Workbench", `tokens.css`, `code.css`; his choice of 11:03: "Workbench but more neat"). Where they say nothing, what follows holds; where the two differ, they count, except for the rules about which PC is which
(mark, name and line on every screen), contrast and sizes of targets, which nobody lowers. The names of the CSS variables in `src/styles/tokens.css` stay, so new values reach every page by
themselves. After the web packages an Opus designer goes over every finished page (P17).

Each PC is one line that never looks like the other. The worst mistake is acting on the wrong PC, so every screen shows which one it is.

| | mercy | girni |
|---|---|---|
| Mark | circle with **M** | square with **G** |
| Fill / text on fill | `#5B4BD6` / white | `#F29A1F` / `#1F1400` |
| Line colour for text and the rail | light `#5141C4`, dark `#A99BFF` | light `#9A5300` (rail `#B36200`), dark `#FFB454` |

Mark, colours and place come from `pcs` in `config.json` (contracts 2) as CSS variables, never from the name of a PC.

- **Decided on 23 December:** the app wears its own colours in Telegram too; Telegram only says dark or light, and its header and background get the app's colours. This wins over the next point.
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
- **Phone first**: see 2.1, which binds every web package.
- **Words that depend on the PC's system** ("Terminal" or "PowerShell", "As root" or "As administrator", the name of the Super key, paths) come from `useSystem` (contracts 24). A page, a button or a row that this PC does not report is absent; what its system has
  and this PC lacks is grey with the reason.
- Safe areas: `--tg-safe-area-inset-*` plus `--tg-content-safe-area-inset-*`, else `env(safe-area-inset-*)`; height
  `var(--tg-viewport-stable-height, 100dvh)`.

Header of a PC screen: mark, name, place ("home desktop" / "office server, shared"), lock state ("unlocked 27 min"), the other PC's mark on the
right (one tap switches, same tab). Telegram header tinted: `setHeaderColor(mix(theme header, line fill, 14 % light, 24 % dark))`.
Screen and terminal keep a 3 px frame in the line colour and a name chip, also in full screen. `document.title` is "mercy · Docketrun Assist", on
Home "Docketrun Assist".

### 2.1 The phone layout is a condition, not a wish

Every page and every state of it, in every web package, holds all of this, in light and dark:

| | Sizes |
|---|---|
| phones | 360×640, 390×844, 430×932 |
| a phone on its side | 640×360, 844×390 |
| tablet | 820×1180, 1180×820 |
| computer | 1280×800, 1440×900 |
| keyboard open | 360×640 and 390×844 with the visible height 300 px less, a field in focus |
| safe areas | 390×844 with 47 px on top and 34 px at the bottom; 844×390 with 47 px on both sides |
| large system font | 360×640 and 390×844 with the root font at 130 % (type and spacing in `rem`) |

1. Nothing is cut off and nothing lies over something else. A text that may be shortened ends with "…" and carries `data-cut`, and its whole text is one tap away.
2. No page scrolls sideways. What is wide by nature (a terminal, a log, a table of ports, an output) scrolls inside its own box.
3. Every control has a target of at least 44×44 px, with 8 px between two that do opposite things.
4. The field in focus and the button that belongs to it stay above the keyboard. The bars at the bottom do not cover the last row of a list.
5. On its side a phone keeps its content: bars shrink or go to the edge, sheets scroll, the screen and the terminal use the whole height.
6. One hand is enough: what is done often lies in the lower half, and nothing needs hovering or a double tap.

**Measured, not judged by eye.** `vpc/web/scripts/fit.mjs <area>…` builds the named areas once, opens every scene of `src/areas/<area>/scenes.mjs` (the core has its own) at all these sizes and ends
with an error that names page, size and element when one of 1 to 4 does not hold. Every area brings scenes for each of its pages and for the states loading, empty, error, offline and the longest
texts that can come. It is among the checks of every web package, and the end-to-end run does the same with the real app on every page of `registry.PAGES` (tests.md 2, scenario 21).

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
Docketrun Assist
(M) mercy                              
Connect this phone to mercy
On the PC run  sudo vpc pair           (or: in a Claude session, ask for the pairing code)
[ Paste code            ]  [ Scan QR ]      Scan QR: phones only (showScanQrPopup)
[ Connect ]
Browser only, below:  [ No code at hand? Connect by number ]
```
States: wrong code (`wrong code, 2 tries left` from the PC), expired, the PC offline, Telegram data too old ("Close and open the app again").
Each PC is connected on its own; Home offers "Connect girni" on girni's card when only mercy is connected.

**girni's own page.** While mercy or its virtual PC is off, `pc.docketrun.in` does not load and only girni's page (`pc-girni.docketrun.in`) is left.
For the browser it is another origin with a key of its own, so the phone has to be connected there once while mercy is on. When girni's topic
`devices` could be read (it needs the unlock) and holds no phone with that `origin`, girni's card and its page "Paired devices" say "Not ready for
when mercy is off · Set up": [Show code] (`vpc.pair.code`) with [Copy], and "In the chat: girni › Status › Paired devices › Open girni's page. Paste
the code there." The name proposed there is "Ajay's phone (girni's page)".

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

### 4.4 Signing in with name and password (browser door; contracts 25)

As soon as he has set a web login, this is the first thing that a browser shows at the address of the login PC:

```
            [logo]  Docketrun Assist
            Name       [______________________]
            Password   [______________________] [show]
            [x] Stay signed in on this device
            [ Sign in ]
            Another way in
```

- **Before the login the page says nothing about him**: no PC, no name, no figure, no place, also not in the title ("Docketrun Assist") or in a refusal. "Another way in" opens code (4.1) and number (4.2), which say "your PC" here.
- A real form, so that the browser's password manager works: `<form>` with a button `type="submit"`, `name="username" autocomplete="username" autocapitalize="none" spellcheck="false"`, `type="password" name="password" autocomplete="current-password"`, labels, Enter sends, pasting and [show] allowed, nothing
  is cleared after a wrong try but the password. After the right one the form leaves the page and the address changes with `history.replaceState`, and where there is `PasswordCredential` the page also calls `navigator.credentials.store`; that is how browsers notice a login that needs no new page.
- "Stay signed in" is on in an installed app, off elsewhere; off means "only for today" (contracts 25.2). While it checks: the button turns, the fields are read only. Wrong: "Name or password is wrong." Too many: "Too many tries. Wait ten minutes, or take another way in." Thrown out by "Not me": "This password
  lets nobody in any more. Set a new one in the app inside Telegram."
- **After it: Home with all his PCs** and their figures, as in Telegram before the unlock. A PC that does not take part: its card says "girni does not show itself here yet. In the app inside Telegram: This app › Web login." A browser that is connected already and has a passkey sees [Use passkey] beside [Sign in].
- **The first control** from this browser (terminal, screen, a switch): a sheet "First time on this browser. Confirm it on your phone, once." with the number of 4.2, for this PC; on the phone the number and his finger. After that the unlock is as always (4.3).
- **On girni's own page** there is never a password field: "Others use this PC too, so your password is not asked here. Sign in at pc.docketrun.in, or connect with a code or a number."

**Setting it up**, in the app inside Telegram, page "This app" of the login PC, section **Web login** (behind the PIN or his finger): "Not set. Anybody can open the address, but gets in only with a code or a number." [Set name and password] → name, password twice (`autocomplete="new-password"`, [show], the reasons of contracts 25.1
under the field while he types, a bar for the length and nothing else) → one line for each other PC: "Show girni too?" [Yes] (girni's PIN or finger). Set: "Name ajay · since 23 December · shows mercy, girni", [New password], "New browsers get control: after a yes on my phone ▾", [Switch off], and the list of browsers of
"Paired devices", each with "looks" or "controls", since when, last used, [Sign out]; [Sign out everywhere]. On a shared PC the section says: "The web login lies on a PC that is yours alone."

He never types the password into the chat, and the bot never asks for it.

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
Each card connects to its own PC: figures from topic `live`, quick switches from `QuickGrid` (`where: 'home'`: the parts whose `home` fits this PC, by
order), "⋯" = Claude, restart, power off. Offline: grey card, hollow ring, "offline since 01:40", last figures with their age,
actions off; when another connected PC names it in `caps.wake` (today mercy names girni), the button [Switch on] runs `power.wake` there and the card
says "Signal sent, waiting for girni · 2:41"; else "cannot be started from here" (mercy). Not connected yet: one button "Connect girni", and when such
a PC does not answer either, only "Not set up yet, or off" (so stands girni until it is installed). Both cards fit on 390×844 without scrolling. The
page served by girni (used when mercy is off) shows girni's card and the line "mercy: open pc.docketrun.in", because mercy does not accept girni's
page.

## 6. Search

Field at the bottom on phones, on top of the sidebar when wide; Ctrl/Cmd K or `/`. Covers: the PC's registry (title and words: reboot/restart,
ip/dns/gateway), settings rows (`settings.index`), and names from open topics (processes, services, containers, apps, networks, devices). A
result shows its path ("Settings › Network › Wi-Fi"), the PC mark, the current value and an inline switch when it is a toggle. Order: exact,
prefix, word, subsequence, then use count; empty field: recent. Chips: All, Settings, Actions, Apps, Files (files search in the Files tab).
A thing the PC lacks stays findable, greyed, with its reason. Pins and order are stored on the PC (`prefs`).

## 7. Paired devices, Activity, This app (from Home's [activity] and the sidebar)

- **Paired devices** (topic `devices`; the phones and browsers that may control this PC, not its hardware): list with door, phone or computer, last
  use, "this one"; rename, remove; **Lock everything** on top and usable before the unlock; **Add a device** (`vpc.pair.code`, shows the code and a
  QR); **Connect a browser** (`vpc.web.door {open: true}`, then the approve screen); on girni "Set up" for its own page (4.1); switch "Browser door"
  (`vpc.web.door`; off: "No browser gets in, also none of yours, until you switch it on in the app inside Telegram"); "Remove all browsers".
- **Activity**: the audit log, newest first (`vpc.audit`, 100 at a time; what leaves a line and what it shows: contracts 16), running and finished jobs
  with progress and Cancel.
- **This app**: version and build of both PCs with [Update now] when there is a newer one (10.3), PIN change, fingerprint on/off, haptics, keyboard shortcuts
  list, installing (10.1), notifications on this device (10.5), **Lock everything**
  (`vpc.lock_all` on every PC that is connected), **Turn off Docketrun Assist** (SPEC.md 7; when the page of this PC serves another connected one, the
  `{note}` is " This page goes with it: girni then opens only at pc-girni.docketrun.in, to which the chat's buttons lead.", and " This phone is not
  connected there yet." while 4.1 still offers "Set up"), and the honest sentences: "This page comes directly from the PC. The Docketrun server passes
  encrypted data: it can cut the connection, not read it." For each connected PC whose `pc.caa` (contracts 5.1) is false it goes on: "But for girni
  the DNS entry that stops this server from getting a certificate of its own is not set yet. Until then whoever controls it could stand between you
  and girni and take your PIN." Then: "Whoever controls the PC, the DNS of docketrun.in, or this device and its browser extensions can see what you do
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
| New version, page and PC do not fit, page does not start | 10.3, 10.4, 10.7 |
| Refused | sheet "girni refused", the PC's reason, the safer way if one exists; never a bare code |
| Nobody logged in, locked screen, no hardware | the control is absent or greyed with one sentence; "Unlock girni" where that is the remedy |
| Empty | one sentence and one button ("No terminal open." [New terminal]) |
| Somebody at girni | banner "A person is using girni. Your input is held." [Take over] |

## 10. The app of its own (PWA): installing, new versions, notifications

Package P13 builds this on the finished app core. Formats, addresses and limits: contracts 19 and 20. It is one app at one address: what the Mini App in Telegram
can do, the installed app can do too. Different are only the way in (4.1, 4.2: a code or a number once, then passkey or PIN in place of
Telegram's fingerprint), that a browser shows no figures before the unlock, and that only the installed app or a browser can get notifications.

### 10.1 Installing

The row **Install as an app** on "This app" (section "This device"), and once, after the first unlock in a browser that can install and is no "Only for today",
a sheet with the same words, [Install] and [Not now]:

| Where | What stands there |
|---|---|
| Chrome, Edge and others that offered it (`beforeinstallprompt`), phone or computer | "Opens like an app, full screen, with its own icon." [Install] → the browser's own question |
| iPhone, iPad (an iPad may call itself a Mac: `maxTouchPoints` > 1) | the steps by hand: "1 Tap Share. 2 Tap Add to Home Screen and leave Open as Web App on. 3 Open Assist from the Home Screen and connect it there: the installed app has a key of its own." |
| Safari on a Mac | "File, then Add to Dock. Connect it there once: it has a key of its own." |
| a browser that cannot (Firefox on a computer) | "This browser cannot install it. Chrome and Edge can." |
| already installed and opened as an app (`display-mode: standalone`) | the row says "Installed" |
| inside Telegram | "As an app of its own: open it in the browser and install it there." [Open in browser] (`openLink("https://<host>/?view=app")`) |

**The key.** Chrome's installed app on Android and on a computer uses the storage of the browser: a phone that is already connected in Chrome stays connected and
has nothing to do. On iPhone, iPad and a Mac's Dock the installed app has a storage of its own, therefore: install first, then connect. The app inside
Telegram is always a device of its own; the installed one is connected once with a code from "Add a device" (copied there, pasted here) or by number.

**No APK file of our own.** Chrome on Android packs the installed app as an APK by itself, with icon, app list, shortcuts and notifications. A file of
his own would open the same page in the same Chrome; it would only be something to hand on or put into a store. It would need a signing key that must never be lost,
a new file for every change of the icon, a proof of ownership at the address, and from 2027 a registration as developer with Google for phones worldwide.

On a computer the app keeps the ordinary title bar in its dark colour (no `window-controls-overlay`: it would save 30 px and take a strip out of every page's
header; the live screen has full screen for that). A shortcut or a notification uses the window that is open.

### 10.2 Opened without an answer

`offline.html`, in the design of the app, light and dark, without any script (contracts 20.2):

- no network on the device: "This phone has no network." [Try again];
- the PC does not answer within 8 s: "mercy does not answer. It may be off, at its disk password, or without a link." [Try again] [Open girni's page]
  (`https://pc-girni.docketrun.in/`; connected there once, 4.1) and "The chat in Telegram works meanwhile." On girni's page the same the other way round.

It tries again by itself every 10 s and goes to the page that he wanted as soon as it answers.

### 10.3 A new version

```
┌ New version of Docketrun Assist ───────────┐
│ • Notifications on your phone, also when   │   what is new since the version that runs here, newest first,
│   the app is closed.                       │   at most 10 lines (`changes`)
│ Terminals, jobs and programs on the PC go  │
│ on. You stay on this page.                 │
│                    [ Later ]  [ Update now ]│
└────────────────────────────────────────────┘
```

- **Never by itself.** The page loads anew only at the tap on **Update now**, and then opens on the page where he was, still unlocked. "Updated." shows once.
- **Never in the way.** While something holds the page (`holdPage`, contracts 17: an open terminal or screen, an upload, unsaved text, a change that waits
  for Keep) or a sheet is open (PIN, a question), the dialog does not come. In its place a line on top says "New version, when you are finished here"; the
  dialog comes when the last hold ends.
- **Later**: silent for 4 hours, or until the app is opened anew, which brings the new version anyway. "This app" shows both versions and [Update now] all the
  time; with a hold it asks first: "A terminal is open. What runs in it goes on. Update now?" (an upload: "The upload stops. Choose the same file again
  and it goes on where it was.").
- Should the page after the update still be the old one, nothing repeats itself: the line says "The new version did not arrive. Try again later."

### 10.4 Page and PC do not fit

Only when the number of the protocol differs (contracts 20.4), which is rare. The card of that PC is grey and says:

- this page is behind and its PC offers another build: "This page is too old for mercy." [Update now];
- this page is behind, but nothing newer is there (girni was updated, mercy not), or girni is behind: "girni and this page do not fit: one of the two is not updated."
  [Open girni's page], which always fits girni, and "A Claude session on mercy updates both: ./vpc/install.sh, then ./vpc/install.sh girni."

### 10.5 Notifications

On "This app", for the device in his hand:

```
Notifications on this phone
  mercy   (on)      girni   (off)              one switch for each connected PC
What mercy tells you here                       only while its switch is on
  Access: new devices, wrong PINs, a browser that asks            (on)
  A change went back                                              (on)
  A long job or command has ended                                 (on)
  A disk is nearly full                                           (on)
  girni does not answer                                           (on)
  mercy's own notifications                                       (off)   "They can show private messages on the lock screen."
Quiet hours   22:30 – 07:00   (off)            "No sound, except for Access."
[ Send a test ]                                 "Sent. Did it arrive?"
```
Below: "While your phone gets them, the chat gets the same messages without a sound. Lock everything also ends them, until you unlock this app again."

- The first switch asks the browser for its permission. Blocked before: "Notifications are blocked for this page. Allow them in the settings of the browser or the phone."
  iPhone in Safari: "Install the app first." with the steps of 10.1. "Only for today": the section is absent.
- Once, after the first unlock of the installed app: a sheet "Shall your PCs tell you here when a job has ended or somebody wants in?" [Switch on] (for every PC that
  is unlocked) [Not now].
- When he sends a test and nothing comes: "Look into the settings of the phone: notifications of Docketrun Assist (or Chrome), Do not disturb, battery saving."
- What a notification opens: contracts 19.5 and 19.6. A PC that is locked for the app shows its unlock sheet first, then the page.
- On a computer notifications come only while the browser runs.
- The offers that the app makes by itself (passkey, installing, notifications) never follow one another: one at each opening, each of them once.

### 10.6 Inside Telegram

Telegram's window has no notifications of its own. In place of 10.5 stands: "Here the chat tells you when somebody wants in or a change went back. Jobs,
disks and a PC that does not answer are told only by the app of its own." [Open in browser]. The dialog of 10.3 is the same there.

### 10.7 When the page itself is broken

A broken version must not lock him out, therefore three ways stay open, none of which needs the app's own scripts:

- Both HTML pages hold a plain text inside `#root`, which the app replaces when it starts. A style alone makes it visible after 10 s: "This page does not start.
  [Load again] · The chat in Telegram works meanwhile. · Other PC: pc-girni.docketrun.in" (the addresses come from `pcs.json` when the page is built).
- An error while drawing shows the same words with [Load again] in place of an empty page. A page that has started sets `data-started` on `<html>`, which the
  installer looks for: a version that does not start is taken back at once (install.md 1).
- The other PC has its own page and its own version, and the chat does not depend on either.

## 11. Done when

Screenshots of Home, the unlock sheet, a hold sheet, search and the change bar (P6), and of the dialog about a new version, the section Notifications, the steps for the
iPhone and the offline page (P13) at 390×844, 1280×800 and 1440×900, light and dark, both
PCs, show nothing cut off, overlapping or wrapped button labels, contrast ≥ 4.5:1, targets ≥ 44 px (skill `ui-floor-check`); keyboard alone
reaches every control with a visible 2 px focus ring in the line colour; `prefers-reduced-motion` removes movement.
